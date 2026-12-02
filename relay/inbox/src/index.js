// Worker entry: wires the handlers in worker.js to the real reMarkable cloud.
import { connect } from "./cloud.js";
import { receive, retryQueue, serve } from "./worker.js";

const cloud = (env) => connect(env.RM_DEVICE_TOKEN);

export default {
  async email(message, env) {
    await receive(message, env, cloud);
  },
  async scheduled(event, env) {
    await retryQueue(env, cloud);
  },
  async fetch(request, env) {
    return serve(request, env);
  },
};
