"""MI residual diagnostics in pm. Largest mismatch is not a fault attribution."""
from dataclasses import dataclass
import numpy as np


@dataclass(frozen=True)
class Diagnostic:
    rms: float
    residuals: tuple
    largest: int
    reason: str

    @property
    def peak(self):
        return abs(self.residuals[self.largest])


def assess(residuals,settings):
    v=np.asarray(residuals,dtype=float)
    if v.shape!=(4,) or not np.isfinite(v).all():
        raise ValueError('四个残差必须有限')
    rms=float(np.sqrt(np.mean(v*v)))
    largest=int(np.argmax(np.abs(v)))
    hits=[]
    for key,name,value in [('gate_rms','RMS',rms),('gate_peak',f'D{largest+1}',abs(v[largest]))]:
        limit=settings.get(key,0)
        if limit>0 and value>limit:
            hits.append(f'{name} {value:.2f} > {limit:g} pm')
    return Diagnostic(rms,tuple(v),largest,'残差拦截 · '+' / '.join(hits) if hits else '')
