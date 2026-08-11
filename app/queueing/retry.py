from datetime import timedelta
def retry_delay(attempts,base,maximum):return min(base*(2**max(attempts-1,0)),maximum)
def retry_at(now,attempts,base,maximum):return now+timedelta(seconds=retry_delay(attempts,base,maximum))
