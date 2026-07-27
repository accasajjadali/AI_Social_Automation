def noop(context,job,payload):
 if payload.get("fail"):raise RuntimeError("controlled permanent failure" if payload.get("permanent") else "controlled retryable failure")
 return {"message":payload.get("message","")}
