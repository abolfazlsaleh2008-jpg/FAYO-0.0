SRC="/home/claude/v2/index.html"
src=open(SRC,encoding="utf-8").read()
def rep(old,new,label):
    global src
    assert src.count(old)==1,(label,src.count(old))
    src=src.replace(old,new); print("OK",label)

rep("      if (navigator.vibrate) navigator.vibrate([400, 200, 400]);\n",
    "      // Browsers block vibration (and log a console error) until the user has tapped the page once.\n"
    "      if (navigator.vibrate && (!navigator.userActivation || navigator.userActivation.hasBeenActive)) navigator.vibrate([400, 200, 400]);\n",
    "vibrate user-activation guard")

rep("async function syncOfflineQueue() {\n  if (offlineQueueSyncInFlight) return;\n",
    "// Single-flight wrapper: several triggers (online event, login, timers) can fire at once; the\n"
    "// in-flight flag inside the worker is only set after its first await, so concurrent calls used\n"
    "// to upload the same queue several times.\n"
    "let offlineQueueSyncPromise = null;\n"
    "function syncOfflineQueue() {\n"
    "  if (offlineQueueSyncPromise) return offlineQueueSyncPromise;\n"
    "  offlineQueueSyncPromise = syncOfflineQueueWorker().finally(() => { offlineQueueSyncPromise = null; });\n"
    "  return offlineQueueSyncPromise;\n"
    "}\n\n"
    "async function syncOfflineQueueWorker() {\n  if (offlineQueueSyncInFlight) return;\n",
    "syncOfflineQueue single-flight")
open(SRC,"w",encoding="utf-8").write(src)
