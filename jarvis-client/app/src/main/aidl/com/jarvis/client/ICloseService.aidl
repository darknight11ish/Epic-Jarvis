// The ONLY things Atlas can ask of the process Shizuku starts for it (the
// owner's choice of 2026-12-31): force-stop one app, or end itself. There is
// deliberately no method that takes a command.
package com.jarvis.client;

interface ICloseService {
    // Shizuku calls this to end the process.
    void destroy() = 16777114;

    // "" when it worked, otherwise one plain sentence.
    String forceStop(String packageName) = 1;
}
