class HandlerRegistry:
 def __init__(self):self._handlers={}
 def register(self,name,handler):self._handlers[name]=handler
 def get(self,name):
  if name not in self._handlers:raise ValueError(f"Unsupported job type: {name}")
  return self._handlers[name]
 def names(self):return set(self._handlers)
