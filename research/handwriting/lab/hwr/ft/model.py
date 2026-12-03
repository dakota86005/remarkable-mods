"""armrest training.py build_model() rebuilt in PyTorch: 5 x Bidirectional(LSTM(64), concat) -> Dense(96, softmax).
Weights are loaded from / written back into english_ascii.tflite (UNIDIRECTIONAL_SEQUENCE_LSTM op inputs:
W_i,W_f,W_c,W_o, R_i,R_f,R_c,R_o, b_i,b_f,b_c,b_o; backward direction = REVERSE_V2 around a unidirectional LSTM)."""
import numpy as np, torch, torch.nn as nn
from ai_edge_litert.interpreter import Interpreter

CELL_CLIP = 10.0   # found by parity testing: the tflite LSTM ops clip the cell state to +-10 (Keras default has none)

class ClipBiLSTM(nn.LSTM):
    """nn.LSTM parameters (so state_dict names match), but a step loop with cell clipping like TFLite."""
    def forward(self, x):
        outs = []
        for sfx, rev in (('', False), ('_reverse', True)):
            W = getattr(self, 'weight_ih_l0' + sfx); R = getattr(self, 'weight_hh_l0' + sfx)
            b = getattr(self, 'bias_ih_l0' + sfx) + getattr(self, 'bias_hh_l0' + sfx)
            xs = torch.flip(x, [1]) if rev else x
            pre = xs @ W.T + b                          # [B, T, 256]
            B_, T = x.shape[0], x.shape[1]
            h = x.new_zeros(B_, 64); c = x.new_zeros(B_, 64); hs = []
            for t in range(T):
                z = pre[:, t] + h @ R.T
                i, f, g, o = z.chunk(4, -1)
                c = torch.clamp(torch.sigmoid(f) * c + torch.sigmoid(i) * torch.tanh(g), -CELL_CLIP, CELL_CLIP)
                h = torch.sigmoid(o) * torch.tanh(c); hs.append(h)
            y = torch.stack(hs, 1)
            outs.append(torch.flip(y, [1]) if rev else y)
        return torch.cat(outs, -1), None

class ArmrestNet(nn.Module):
    def __init__(self, dropout=0.0):
        super().__init__()
        self.lstms = nn.ModuleList([ClipBiLSTM(4 if i == 0 else 128, 64, batch_first=True, bidirectional=True) for i in range(5)])
        self.drop = nn.Dropout(dropout)
        self.fc = nn.Linear(128, 96)
    def forward(self, x):            # x: [B, 512, 4] -> log-probs [B, 512, 96]
        for l in self.lstms: x, _ = l(self.drop(x))
        return torch.log_softmax(self.fc(x), -1)

def tflite_lstm_map(path):
    it = Interpreter(path, experimental_preserve_all_tensors=True); it.allocate_tensors()
    ops = [o for o in it._get_ops_details() if o['op_name'] == 'UNIDIRECTIONAL_SEQUENCE_LSTM']
    fc = [o for o in it._get_ops_details() if o['op_name'] == 'FULLY_CONNECTED'][0]
    # layer order: ops come in pairs (backward = input is a REVERSE_V2 output, forward = the other)
    rev_outputs = {int(o['outputs'][0]) for o in it._get_ops_details() if o['op_name'] == 'REVERSE_V2'}
    layers = []
    for a, b in zip(ops[0::2], ops[1::2]):
        bwd, fwd = (a, b) if int(a['inputs'][0]) in rev_outputs else (b, a)
        layers.append((fwd, bwd))
    return it, layers, fc

def load_from_tflite(model, path):
    it, layers, fc = tflite_lstm_map(path)
    g = lambda i: it.get_tensor(int(i)).astype(np.float32)
    with torch.no_grad():
        for l, (fwd, bwd) in zip(model.lstms, layers):
            for op, sfx in ((fwd, ''), (bwd, '_reverse')):
                ins = op['inputs']
                W = np.concatenate([g(i) for i in ins[1:5]]); R = np.concatenate([g(i) for i in ins[5:9]]); B = np.concatenate([g(i) for i in ins[12:16]])
                getattr(l, 'weight_ih_l0' + sfx).copy_(torch.from_numpy(W)); getattr(l, 'weight_hh_l0' + sfx).copy_(torch.from_numpy(R))
                getattr(l, 'bias_ih_l0' + sfx).copy_(torch.from_numpy(B)); getattr(l, 'bias_hh_l0' + sfx).zero_()
        model.fc.weight.copy_(torch.from_numpy(g(fc['inputs'][1]))); model.fc.bias.copy_(torch.from_numpy(g(fc['inputs'][2])))
    return model

def export_to_tflite(model, src, dst):
    """Write the model's weights into a copy of the original flatbuffer by replacing each constant's bytes in place."""
    it, layers, fc = tflite_lstm_map(src)
    data = bytearray(open(src, 'rb').read()); done = 0
    def put(idx, arr):
        nonlocal done
        old = it.get_tensor(int(idx)).astype(np.float32).tobytes(); new = np.ascontiguousarray(arr, np.float32).tobytes()
        assert len(old) == len(new); pos = data.find(old); assert pos >= 0 and data.find(old, pos + 1) < 0, f'tensor {idx} not unique'
        data[pos:pos + len(old)] = new; done += 1
    sd = {k: v.detach().cpu().numpy() for k, v in model.state_dict().items()}
    for li, (fwd, bwd) in enumerate(layers):
        for op, sfx in ((fwd, ''), (bwd, '_reverse')):
            ins = op['inputs']; W = sd[f'lstms.{li}.weight_ih_l0{sfx}']; R = sd[f'lstms.{li}.weight_hh_l0{sfx}']
            B = sd[f'lstms.{li}.bias_ih_l0{sfx}'] + sd[f'lstms.{li}.bias_hh_l0{sfx}']
            for gi in range(4):
                put(ins[1 + gi], W[gi * 64:(gi + 1) * 64]); put(ins[5 + gi], R[gi * 64:(gi + 1) * 64]); put(ins[12 + gi], B[gi * 64:(gi + 1) * 64])
    put(fc['inputs'][1], sd['fc.weight']); put(fc['inputs'][2], sd['fc.bias'])
    open(dst, 'wb').write(bytes(data)); return done
