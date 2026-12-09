from .interval import Interval
from dataclasses import dataclass
from .decorations import Decoration, combine
from gmpy2 import mpfr as Number
from gmpy2 import is_nan, context, get_context

ctx = get_context()
ctx.precision = 53
ctx.emin = -1073
ctx.emax = 1024

@dataclass(frozen=True)
class DecoratedInterval:
  """
  Represent an IEEE 1788.1-compliant interval paired with a decoration and NaI flag.

  Parameters
  ----------
  interval : Interval or str, optional
      Underlying bare interval or decorated interval string representation.
      Defaults to an empty interval.
  decoration : Decoration, optional
      Interval decoration indicating validity and continuity properties.
      Defaults to ``Decoration.COM``.
  nai : bool, optional
      Whether the value represents a Not-an-Interval (NaI). Defaults to False.

  Attributes
  ----------
  interval : Interval
      Underlying bare interval.
  decoration : Decoration
      Interval decoration level.
  nai : bool
      True if the decorated interval is a NaI, False otherwise.
  """
  interval: Interval = Interval.empty()
  decoration: Decoration = Decoration.COM
  nai: bool = False
    
  def __post_init__(self):

    bound_types = (int, float, Number, str)
    is_endpoint_pair = (
      isinstance(self.interval, bound_types)
      and isinstance(self.decoration, bound_types)
      and not (isinstance(self.interval, str) and ("[" in self.interval or "_" in self.interval))
    )

    if is_endpoint_pair:
      lo = self.interval
      hi = self.decoration
      resolved_dec = self.nai if isinstance(self.nai, Decoration) else Decoration.COM
      resolved_nai = False if isinstance(self.nai, Decoration) else bool(self.nai)
      try:
        object.__setattr__(self, "interval", Interval(lo, hi))
        object.__setattr__(self, "decoration", resolved_dec)
        object.__setattr__(self, "nai", resolved_nai)
      except Exception:
        object.__setattr__(self, "interval", Interval(Number('nan'), Number('nan')))
        object.__setattr__(self, "decoration", Decoration.ILL)
        object.__setattr__(self, "nai", True)
        return

    if isinstance(self.interval, str):
      try:
        parsed_decoration = DecoratedInterval.from_string(self.interval)
        object.__setattr__(self, "interval", parsed_decoration.interval)
        object.__setattr__(self, "decoration", parsed_decoration.decoration)
        object.__setattr__(self, "nai", parsed_decoration.nai)
      except Exception:
        object.__setattr__(self, "interval", Interval(Number('nan'), Number('nan')))
        object.__setattr__(self, "decoration", Decoration.ILL)
        object.__setattr__(self, "nai", True)
        return
      
    if not isinstance(self.interval, Interval):
      object.__setattr__(self, "nai", True)
      object.__setattr__(self, "interval", Interval(Number('nan'), Number('nan')))
      object.__setattr__(self, "decoration", Decoration.ILL)

    if not isinstance(self.decoration, Decoration):
      object.__setattr__(self, "nai", True)
      object.__setattr__(self, "interval", Interval(Number('nan'), Number('nan')))
      object.__setattr__(self, "decoration", Decoration.ILL)

    if self.nai:
      if self.decoration != Decoration.ILL:
        object.__setattr__(self, "decoration", Decoration.ILL)
        object.__setattr__(self, "interval", Interval(Number('nan'), Number('nan')))

    if self.decoration == Decoration.ILL:
      object.__setattr__(self, "nai", True)
      object.__setattr__(self, "interval", Interval(Number('nan'), Number('nan')))

    if is_nan(self.interval.lo) or is_nan(self.interval.hi):
      object.__setattr__(self, "nai", True)
      object.__setattr__(self, "interval", Interval(Number('nan'), Number('nan')))
      object.__setattr__(self, "decoration", Decoration.ILL)

    if self.interval.is_empty and not self.nai:
      object.__setattr__(self, "decoration", Decoration.TRV)

    if not self.interval.is_bounded and not self.nai and not self.interval.is_empty and self.decoration > Decoration.DAC:
      object.__setattr__(self, "decoration", Decoration.DAC)

  
  @classmethod
  def empty(cls):
    """
    Construct an empty decorated interval with ``TRV`` decoration.

    Returns
    -------
    DecoratedInterval
        Empty decorated interval.
    """
    return cls(Interval.empty(), Decoration.TRV)
  
  @classmethod
  def entire(cls):
    """
    Construct the entire real decorated interval with ``DAC`` decoration.

    Returns
    -------
    DecoratedInterval
        Unbounded decorated interval spanning all real numbers.
    """
    return cls(Interval.entire(), Decoration.DAC)

  @classmethod
  def new_nai(cls):
    """
    Construct a Not-an-Interval (NaI) with ``ILL`` decoration.

    Returns
    -------
    DecoratedInterval
        NaI decorated interval instance.
    """
    return cls(Interval(Number('nan'), Number('nan')), Decoration.ILL, nai = True)

  @classmethod
  def _coerce(cls, value):
    if isinstance(value, cls):
      return value

    if isinstance(value, Interval):
      if value.is_empty:
        return cls(value, Decoration.TRV)
      if not value.is_bounded:
        return cls(value, Decoration.DAC)
      return cls(value, Decoration.COM)

    if isinstance(value, str):
      try:
        x = cls.from_string(value)
        return(x)
      except Exception:
        return cls.new_nai()
    
    try:
      bare_interval = Interval._coerce(value)
      return cls._coerce(bare_interval)
    except Exception as e:
      return cls.new_nai()

  @classmethod
  def from_string(cls, s: str):
    """
    Parse a decorated interval from a string representation.

    Parameters
    ----------
    s : str
        String representation of an interval, optionally suffixed with a
        decoration (e.g., ``"[1, 2]_com"`` or ``"[nai]"``).

    Returns
    -------
    DecoratedInterval
        Parsed decorated interval, or a NaI if parsing fails.
    """
    s_s = s.strip()

    if s_s in ("[nan]", "[nai]", "nai", "[nai]_ill", "[nan, nan]_ill"):
      return cls.new_nai()

    if "_" in s_s:
      interval_part, dec_part = s.rsplit("_", 1)
      try:
        dec = Decoration[dec_part.upper()]
      except KeyError:
        return cls.new_nai()
      try:
        bare_int = Interval.from_string(interval_part)
      except ValueError:
        return cls.new_nai()
    else:
      try:
        bare_int = Interval.from_string(s_s)
      except ValueError:
        return cls.new_nai()
      if bare_int.is_empty:
        dec = Decoration.TRV
      elif bare_int.lo == Number('-inf') or bare_int.hi == Number('inf'):
        dec = Decoration.DAC
      else:
        dec = Decoration.COM
    return cls(bare_int, dec)

  @property
  def is_nai(self):
    """
    Check whether this decorated interval is a Not-an-Interval (NaI).

    Returns
    -------
    bool
        True if this instance is a NaI, False otherwise.
    """
    return self.nai

  @property
  def is_empty(self):
    """
    Check whether the underlying bare interval is empty.

    Returns
    -------
    bool
        True if the underlying interval is empty, False otherwise.
    """
    return self.interval.is_empty

  @property
  def is_entire(self):
    """
    Check whether the underlying bare interval spans all real numbers.

    Returns
    -------
    bool
        True if the underlying interval is entire, False otherwise.
    """
    return self.interval.is_entire

  @property
  def is_common(self):
    """
    Check whether the decorated interval is non-NaI, non-empty, and bounded.

    Returns
    -------
    bool
        True if non-NaI and the underlying interval is common, False otherwise.
    """
    if self.is_nai:
      return False
    return self.interval.is_common

  @property
  def width(self):
    """
    Compute the width of the underlying interval with upward rounding.

    Returns
    -------
    Number
        Interval width, or NaN if this instance is a NaI.
    """
    if self.is_nai:
      return Number('nan')
    return self.interval.width

  @property
  def is_singleton(self):
    """
    Check whether the decorated interval is a non-NaI single point.

    Returns
    -------
    bool
        True if non-NaI and lower bound equals upper bound, False otherwise.
    """
    if self.is_nai:
      return False
    return self.interval.lo == self.interval.hi

  @property
  def radius(self):
    """
    Compute the radius of the underlying interval with upward rounding.

    Returns
    -------
    Number
        Interval radius, or NaN if this instance is a NaI.
    """
    if self.is_nai:
      return Number('nan')
    return self.interval.radius

  @property
  def midpoint(self):
    """
    Compute the midpoint of the underlying interval.

    Returns
    -------
    Number
        Interval midpoint approximation, or NaN if this instance is a NaI.
    """
    if self.is_nai:
      return Number('nan')
    return self.interval.midpoint

  @property
  def magnitude(self):
    """
    Compute the magnitude of the underlying interval.

    Returns
    -------
    Number
        Interval magnitude, or NaN if this instance is a NaI.
    """
    if self.is_nai:
      return Number('nan')
    return self.interval.magnitude

  @property
  def mignitude(self):
    """
    Compute the mignitude of the underlying interval.

    Returns
    -------
    Number
        Interval mignitude, or NaN if this instance is a NaI.
    """
    if self.is_nai:
      return Number('nan')
    return self.interval.mignitude

  def contains(self, x):
    """
    Check whether a real value lies within the decorated interval.

    Parameters
    ----------
    x : Number, float, or int
        Value to test for membership.

    Returns
    -------
    bool
        True if non-NaI and x lies within the underlying interval, False otherwise.
    """
    if self.is_nai:
      return False
    return self.interval.contains(x)

  def subset(self, other):
    """
    Check whether this decorated interval is a subset of another.

    Parameters
    ----------
    other : DecoratedInterval or object
        Candidate superset interval or coercible value.

    Returns
    -------
    bool
        True if neither is NaI and self is a subset of other, False otherwise.
    """
    other = self._coerce(other)
    if self.is_nai or other.is_nai:
      return False
    return self.interval.subset(other.interval)

  def proper_subset(self, other):
    """
    Check whether this decorated interval is a proper subset of another.

    Parameters
    ----------
    other : DecoratedInterval or object
        Candidate strict superset interval or coercible value.

    Returns
    -------
    bool
        True if neither is NaI and self is a proper subset of other, False otherwise.
    """
    other = self._coerce(other)
    if self.is_nai or other.is_nai:
      return False
    return self.interval.proper_subset(other.interval)

  def overlaps(self, other):
    """
    Check whether this decorated interval overlaps another.

    Parameters
    ----------
    other : DecoratedInterval or object
        Interval or coercible value to test for overlap.

    Returns
    -------
    bool
        True if neither is NaI and the underlying intervals overlap, False otherwise.
    """
    other = self._coerce(other)
    if self.is_nai or other.is_nai:
      return False
    return self.interval.overlaps(other.interval)

  def disjoint(self, other):
    """
    Check whether this decorated interval is disjoint from another.

    Parameters
    ----------
    other : DecoratedInterval or object
        Interval or coercible value to test for disjointness.

    Returns
    -------
    bool
        True if neither is NaI and the underlying intervals are disjoint, False otherwise.
    """
    other = self._coerce(other)
    if self.is_nai or other.is_nai:
      return False
    return self.interval.disjoint(other.interval)

  def precedes(self, other):
    """
    Check whether this decorated interval precedes another.

    Parameters
    ----------
    other : DecoratedInterval or object
        Interval or coercible value to compare against.

    Returns
    -------
    bool
        True if neither is NaI and self precedes other, False otherwise.
    """
    other = self._coerce(other)
    if self.is_nai or other.is_nai:
      return False
    return self.interval.precedes(other.interval)
  
  def meets(self, other):
    """
    Check whether this decorated interval meets another at a boundary point.

    Parameters
    ----------
    other : DecoratedInterval or object
        Interval or coercible value to test for boundary contact.

    Returns
    -------
    bool
        True if neither is NaI and the underlying intervals meet, False otherwise.
    """
    other = self._coerce(other)
    if self.is_nai or other.is_nai:
      return False
    return self.interval.meets(other.interval)

  def sup_sub(self, other):
    """
    Subtract upper bounds of the underlying intervals with upward rounding.

    Parameters
    ----------
    other : DecoratedInterval or object
        Interval or coercible value whose upper bound is subtracted.

    Returns
    -------
    Number or bool
        Upward-rounded upper-bound difference, or False if either operand is NaI.
    """
    other = self._coerce(other)
    if self.is_nai or other.is_nai:
      return False
    return self.interval.sup_sub(other.interval)

  def interior(self, other):
    """
    Check whether this decorated interval lies strictly inside another's interior.

    Parameters
    ----------
    other : DecoratedInterval or object
        Outer interval or coercible value.

    Returns
    -------
    bool
        True if neither is NaI and self lies in other's interior, False otherwise.
    """
    other = self._coerce(other)
    if self.is_nai or other.is_nai:
      return False
    return self.interval.interior(other.interval)

  def inf_sub(self, other):
    """
    Subtract lower bounds of the underlying intervals with downward rounding.

    Parameters
    ----------
    other : DecoratedInterval or object
        Interval or coercible value whose lower bound is subtracted.

    Returns
    -------
    Number or bool
        Downward-rounded lower-bound difference, or False if either operand is NaI.
    """
    other = self._coerce(other)
    if self.is_nai or other.is_nai:
      return False
    return self.interval.inf_sub(other.interval)

  def __repr__(self):
    if self.nai:
      return "DecoratedInterval(nai)"

    return (
      f"DecoratedInterval("
      f"{self.interval}, "
      f"{str(self.decoration)})")

  def __str__(self):
    if self.nai:
      return "[nai]_ill"
    int_str = str(self.interval)
    dec_str = self.decoration.name.lower()
    return f"{int_str}_{dec_str}"

  def __add__(self, other):
    from .decorated_arithmetic import add
    other = self._coerce(other)
    if self.is_nai or other.is_nai:
      return DecoratedInterval.new_nai()
    return add(self, other)

  def __sub__(self, other):
    from .decorated_arithmetic import sub
    other = self._coerce(other)
    if self.is_nai or other.is_nai:
      return DecoratedInterval.new_nai()
    return sub(self, other)

  def __mul__(self, other):
    from .decorated_arithmetic import mul
    other = self._coerce(other)
    if self.is_nai or other.is_nai:
      return DecoratedInterval.new_nai()
    return mul(self, other)

  def __truediv__(self, other):
    from .decorated_arithmetic import div
    other = self._coerce(other)
    if self.is_nai or other.is_nai:
      return DecoratedInterval.new_nai()
    return div(self, other)

  def __radd__(self, other):
    from .decorated_arithmetic import add
    other = self._coerce(other)
    if self.is_nai or other.is_nai:
      return DecoratedInterval.new_nai()
    return add(other, self)

  def __rsub__(self, other):
    from .decorated_arithmetic import sub
    other = self._coerce(other)
    if self.is_nai or other.is_nai:
      return DecoratedInterval.new_nai()
    return sub(other, self)

  def __rmul__(self, other):
    from .decorated_arithmetic import mul
    other = self._coerce(other)
    if self.is_nai or other.is_nai:
      return DecoratedInterval.new_nai()
    return mul(other, self)

  def __rtruediv__(self, other):
    from .decorated_arithmetic import div
    other = self._coerce(other)
    if self.is_nai or other.is_nai:
      return DecoratedInterval.new_nai()
    return div(other, self)

  def __lt__(self, other):
    other = self._coerce(other)
    if self.is_nai or other.is_nai:
      return False
    return self.interval < other.interval

  def __gt__(self, other):
    other = self._coerce(other)
    if self.is_nai or other.is_nai:
      return False
    return self.interval > other.interval

  def strictly_less_than(self, other):
    """
    Check whether both bounds of this decorated interval are strictly less than another.

    Parameters
    ----------
    other : DecoratedInterval or object
        Decorated interval or coercible value to compare against.

    Returns
    -------
    bool
        True if neither is NaI and both bounds are strictly less than other's,
        False otherwise.
    """
    other = self._coerce(other)
    if self.is_nai or other.is_nai:
      return False
    return self.interval.strictly_less_than(other.interval)

  def intersection(self, other):
    """
    Compute the set intersection of two decorated intervals.

    Parameters
    ----------
    other : DecoratedInterval or object
        Decorated interval or coercible value to intersect with.

    Returns
    -------
    DecoratedInterval
        Intersection interval with combined decoration (at most ``TRV``),
        or a NaI if either operand is NaI.
    """
    other = self._coerce(other)
    if self.is_nai or other.is_nai:
      return DecoratedInterval.new_nai()

    interval = self.interval.intersection(other.interval)
    dec = combine(self.decoration, other.decoration, Decoration.TRV)
    return DecoratedInterval(interval, dec)

  def hull(self, other):
    """
    Compute the interval hull of two decorated intervals.

    Parameters
    ----------
    other : DecoratedInterval or object
        Second decorated interval or coercible value.

    Returns
    -------
    DecoratedInterval
        Smallest interval enclosing both operands with combined decoration
        (at most ``TRV``), or a NaI if either operand is NaI.
    """
    other = self._coerce(other)
    if self.is_nai or other.is_nai:
      return DecoratedInterval.new_nai()
    interval = self.interval.hull(other.interval)
    dec = combine(self.decoration, other.decoration, Decoration.TRV)
    return DecoratedInterval(interval, dec)

  def __eq__(self, other):
    other = self._coerce(other)
    if self.is_nai or other.is_nai:
      return False
    if (self.interval.lo == other.interval.lo) and (self.interval.hi == other.interval.hi):
      return True
    return False

  def strictly_precedes(self, other):
    """
    Check whether this decorated interval lies strictly below another.

    Parameters
    ----------
    other : DecoratedInterval or object
        Decorated interval or coercible value to compare against.

    Returns
    -------
    bool
        True if neither is NaI and this interval strictly precedes other,
        False otherwise.
    """
    other = self._coerce(other)
    if self.is_nai or other.is_nai:
      return False
    return self.interval.strictly_precedes(other.interval)

  def __neg__(self):
    if self.is_nai:
      return DecoratedInterval.new_nai()
    return DecoratedInterval(-self.interval, self.decoration)
  
  @property
  def inf(self):
    """
    Return the infimum (lower bound) of the underlying interval.

    Returns
    -------
    Number
        Lower bound of the interval, or NaN if this instance is a NaI.
    """
    if self.is_nai:
      return Number('nan')
    return self.interval.lo

  @property
  def sup(self):
    """
    Return the supremum (upper bound) of the underlying interval.

    Returns
    -------
    Number
        Upper bound of the interval, or NaN if this instance is a NaI.
    """
    if self.is_nai:
      return Number('nan')
    return self.interval.hi
