"""Per-feed retry deadlines; Retry-After is a lower bound, not a suggestion."""
import email.utils
import time

class RetrySchedule:
    def __init__(self,interval,minimum=60,maximum=3600,clock=time.time):
        self.interval=interval;self.minimum=minimum;self.maximum=maximum;self.clock=clock
        self.deadline=0;self.failures=0
    def ready(self):return self.clock()>=self.deadline
    def success(self):self.failures=0;self.deadline=self.clock()+self.interval
    def failure(self,error=None):
        self.failures+=1
        delay=min(self.maximum,self.minimum*2**min(self.failures-1,16))
        headers=getattr(error,'headers',None)
        value=headers.get('Retry-After','') if headers else ''
        try:delay=max(delay,float(value))
        except (ValueError,TypeError):
            try:delay=max(delay,email.utils.parsedate_to_datetime(value).timestamp()-self.clock())
            except (ValueError,TypeError,OverflowError):pass
        self.deadline=self.clock()+delay
    def remaining(self):return max(0,self.deadline-self.clock())
