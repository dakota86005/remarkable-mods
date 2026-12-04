// Request bookkeeping lives here, in plain JS, not in QML var properties: xochitl's Qt silently drops
// in-place changes to objects held in a `property var` (see the covers 1.0.0 bug), and replies are
// built up chunk by chunk.
.pragma library
var pending = {};
var seq = 0;
var relAsked = {};      // pages whose related link has been asked for
var place = null;       // where Ink was when it turned to a page in xochitl, so a reopened Ink comes back there
