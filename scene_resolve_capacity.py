"""Read-only, user-assisted calibration of the actual F6 Lua input path."""
from uuid import uuid4

SAFE_BUDGET=30*1024
DEFAULT_BUDGET=8*1024*1024
MIN_BUDGET=16*1024
MAX_PROBE=16*1024*1024
MAX_BUDGET=15*1024*1024
STEP=4*1024

def valid_budget(value):
    return value if type(value) is int and MIN_BUDGET<=value<=MAX_BUDGET else DEFAULT_BUDGET

def make_probe(size,nonce=None):
    """Exact UTF-8 command size, mixed Unicode data, computed checksum reply.
    The reply cannot equal the echoed input. No Resolve API, global state or IO.
    """
    if type(size) is not int or not MIN_BUDGET<=size<=MAX_PROBE:raise ValueError('Invalid probe size')
    nonce=nonce or uuid4().hex
    if not isinstance(nonce,str) or len(nonce)!=32 or any(c not in '0123456789abcdef' for c in nonce):raise ValueError('Invalid nonce')
    prefix='do local s="'
    suffix='";local h=0;for i=1,#s do h=(h*131+s:byte(i))%2147483647 end;print("SS_".."CAPACITY|'+nonce+'|"..#s.."|"..h) end'
    n=size-len((prefix+suffix).encode('utf-8'))
    unit='Ab09_à漢'
    q,r=divmod(n,len(unit.encode('utf-8')))
    data=unit*q+'x'*r
    command=prefix+data+suffix
    assert len(command.encode('utf-8'))==size
    h=0
    for b in data.encode('utf-8'):h=(h*131+b)%2147483647
    return command,f'SS_CAPACITY|{nonce}|{n}|{h}'

class CapacitySearch:
    def __init__(self):
        self.low=0
        self.high=None
        self.next_size=32*1024
    @property
    def budget(self):
        return min(MAX_BUDGET,max(MIN_BUDGET,int(self.low*.95)//1024*1024)) if self.low else SAFE_BUDGET
    def record(self,ok):
        if self.next_size is None:raise ValueError('Calibration finished')
        size=self.next_size
        if ok:self.low=max(self.low,size)
        else:self.high=size if self.high is None else min(self.high,size)
        if self.high is None:
            self.next_size=min(MAX_PROBE,size*2) if size<MAX_PROBE else None
        else:
            lo=max(self.low,MIN_BUDGET-STEP)
            if self.high-lo<=STEP:self.next_size=None
            else:self.next_size=((lo+self.high)//(2*STEP))*STEP
        return self.next_size
