from dataclasses import dataclass
from gmpy2 import mpfr, RoundUp, RoundDown, context, get_context, is_nan, is_infinite, next_below, is_zero
import re
from typing import Tuple

ctx = get_context()
ctx.precision = 53
ctx.emin = -1074
ctx.emax = 1024

BOX_REGEX = re.compile(r"^\[\s*([^,;\]]+?)\s*(?:[,;]\s*([^,;\]]*?))?\s*\]$")
UNC_REGEX = re.compile(r"^([^?]+)\?(.*)$")

Number = mpfr
@dataclass(frozen = True)
class Interval:
    """
    Represent a closed IEEE 1788.1-compliant interval with outward rounding.

    Parameters
    ----------
    lo : Number or str, optional
        Lower bound of the interval or an interval string representation.
        Defaults to negative infinity.
    hi : Number or str, optional
        Upper bound of the interval. Defaults to positive infinity.

    Attributes
    ----------
    lo : Number
        Directed downward-rounded lower bound.
    hi : Number
        Directed upward-rounded upper bound.
    """
    lo: Number = Number('-inf')
    hi: Number = Number('inf')

    def __post_init__(self):

        if isinstance(self.lo, str):
            parsed_interval = Interval.from_string(self.lo)
            if not (is_nan(parsed_interval.lo) or is_nan(parsed_interval.hi)):
                object.__setattr__(self, "lo", parsed_interval.lo)
                object.__setattr__(self, "hi", parsed_interval.hi)
            else:
                pass
                
        
        with context(get_context(), round=RoundDown):
            lo = Number(self.lo)
        with context(get_context(), round=RoundUp):
            hi = Number(self.hi)

        if lo > hi:
            object.__setattr__(self, "lo", Number('inf'))
            object.__setattr__(self, "hi", Number('-inf'))

        if is_nan(lo) or is_nan(hi):
            object.__setattr__(self, "lo", Number('NaN'))
            object.__setattr__(self, "hi", Number('NaN'))
        
        elif lo == Number('-inf') and hi == Number('-inf'):
            object.__setattr__(self, "lo", Number('NaN'))
            object.__setattr__(self, "hi", Number('NaN'))
        
        elif lo == Number('inf') and hi == Number('inf'):
            object.__setattr__(self, "lo", Number('NaN'))
            object.__setattr__(self, "hi", Number('NaN'))

        else:
            object.__setattr__(self, "lo", lo)
            object.__setattr__(self, "hi", hi)

    @classmethod
    def empty(cls):
        """
        Construct an empty interval.

        Returns
        -------
        Interval
            Empty interval represented with bounds (+inf, -inf).
        """
        return cls(Number('inf'), Number('-inf'))
    @classmethod
    def entire(cls):
        """
        Construct the entire real interval (-inf, +inf).

        Returns
        -------
        Interval
            Unbounded interval spanning all real numbers.
        """
        return cls(Number('-inf'), Number('inf'))

    @classmethod
    def _coerce(cls, value):
        if isinstance(value, cls):
            return value
        if isinstance(value, str):
            return cls.from_string(value)
        if hasattr(value, "interval"):
            return value.interval
        return cls(value, value)

    @classmethod
    def from_string(cls, s: str):
        """
        Parse an interval from a string representation.

        Parameters
        ----------
        s : str
            Interval string in bracket or uncertainty notation.

        Returns
        -------
        Interval
            Parsed interval with outward-rounded bounds.
        """
        content = s.strip()
        content_compact = "".join(content.split()).lower()

        if content_compact in ("[]", "[empty]"):
            return cls.empty()
        if content_compact in ("[entire]", "[,]"):
            return cls(Number('-inf'), Number('inf'))

        box_match = BOX_REGEX.match(content)
        if box_match:
            left, right = box_match.groups()
            if right is None:
                lo = cls._parse_bound(left, round_up = False)
                hi = cls._parse_bound(left, round_up = True)
            else:
                lo = cls._parse_bound(left, round_up = False)
                hi = cls._parse_bound(right, round_up = True)
            return cls(lo, hi)

        unc_match = UNC_REGEX.match(content)
        if unc_match:
            lo, hi = cls._parse_uncertainty(content)
            return cls(lo, hi)

        return Interval(Number('nan'), Number('nan'))

    @classmethod 
    def _parse_bound(cls, s: str, round_up: bool):
        s_clean = s.strip() if s else ""
        s_lower = s_clean.lower()
        if not s_clean:
            return Number('inf') if round_up else Number('-inf')
        if s_lower in ('inf', '+inf', 'infinity', '+infinity'):
            return Number('inf')
        if s_lower in ('-inf', '-infinity'):
            return Number('-inf')

        target_round = RoundUp if round_up else RoundDown
        
        with context(get_context(), round = target_round):
            if '/' in s_clean:
                parts = s_clean.split('/')
                if len(parts) == 2:
                    return Number(parts[0]) / Number(parts[1])
        
            return Number(s_clean)
    
    @classmethod
    def _parse_uncertainty(cls, text: str):
        if "??" in text:
            if text.lower().endswith("??u"):
                center_str = text.split("??")[0]
                lo = cls._parse_bound(center_str, round_up = False)
                return lo, Number('inf')
            elif text.lower().endswith("??d"):
                center_str = text.split("??")[0]
                hi = cls._parse_bound(center_str, round_up = True)
                return Number('-inf'), hi
            else:
                return Number('-inf'), Number('inf')

        match = UNC_REGEX.match(text)
        if not match:
            raise ValueError("Malformed Uncertainty Syntax")

        center_str, unc_str = match.groups()
        center_str = center_str.strip()
        unc_str = unc_str.strip() if unc_str else ""
        unc_str_lower = unc_str.lower()

        dec_digits = 0
        check_str = center_str.lower().lstrip('+-')
        if '.' in center_str and not check_str.startswith('0x'):
            dec_digits = len(center_str.split('.')[1])

        is_upper_only = 'u' in unc_str_lower
        is_lower_only = 'd' in unc_str_lower
        if is_upper_only:
            unc_str_lower = unc_str_lower.replace('u', '')
        if is_lower_only:
            unc_str_lower = unc_str_lower.replace('d', '')

        unc_str_lower = unc_str_lower.strip()

        # --- UPPER BOUND (hi) ---
        if is_lower_only:
            with context(get_context(), round = RoundUp):
                hi = Number(center_str)
                if 'e' in unc_str_lower:
                    _, exp_part = unc_str_lower.split('e')
                    scale_factor = Number(10) ** int(exp_part)
                    hi = hi * scale_factor
        else:
            with context(get_context(), round = RoundUp):
                mid_hi = Number(center_str)
                if not unc_str_lower:
                    tol_hi = Number('0.5') * (Number(10) ** (-dec_digits))
                elif 'e' in unc_str_lower:
                    unc_digits, exp_part = unc_str_lower.split('e')
                    u_val = Number(unc_digits) if unc_digits else Number('0.5')
                    base_tol = u_val * (Number(10) ** (-dec_digits))
                    scale_factor = Number(10) ** int(exp_part)
                    mid_hi = mid_hi * scale_factor
                    tol_hi = base_tol * scale_factor
                else:
                    tol_hi = Number(unc_str_lower) * (Number(10) ** (-dec_digits))

                hi = mid_hi + tol_hi

        if is_upper_only:
            with context(get_context(), round = RoundDown):
                mid_lo = Number(center_str)
                if 'e' in unc_str_lower:
                    _, exp_part = unc_str_lower.split('e')
                    scale_factor = (Number(10) ** int(exp_part))
                    mid_lo = mid_lo * scale_factor
                lo = mid_lo
        else:
            with context(get_context(), round = RoundUp):
                if not unc_str_lower:
                    tol_lo = Number('0.5') * (Number(10) ** (-dec_digits))
                elif 'e' in unc_str_lower:
                    unc_digits, exp_part = unc_str_lower.split('e')
                    u_val = Number(unc_digits) if unc_digits else Number('0.5')
                    base_tol = u_val * (Number(10) ** (-dec_digits))
                    scale_factor = Number(10) ** int(exp_part)
                    tol_lo = base_tol * scale_factor
                else:
                    tol_lo = Number(unc_str_lower) * (Number(10) ** (-dec_digits))

            with context(get_context(), round = RoundDown):
                mid_lo = Number(center_str)
                if 'e' in unc_str_lower:
                    _, exp_part = unc_str_lower.split('e')
                    scale_factor = Number(10) ** int(exp_part)
                    mid_lo = mid_lo * scale_factor

                lo = mid_lo - tol_lo
        
        return lo, hi
            
        
    
    @property
    def is_common(self):
        """
        Check whether the interval is non-empty and bounded.

        Returns
        -------
        bool
            True if the interval is bounded, non-empty, and non-NaN, False otherwise.
        """
        if not is_nan(self.lo) and self.is_bounded and not self.is_empty:
            return True
        return False
    
    @property
    def is_empty(self):
        """
        Check whether the interval is empty.

        Returns
        -------
        bool
            True if the lower bound exceeds the upper bound, False otherwise.
        """
        return self.lo > self.hi
    
    @property
    def is_entire(self):
        """
        Check whether the interval spans the entire real line (-inf, +inf).

        Returns
        -------
        bool
            True if unbounded in both directions and non-empty, False otherwise.
        """
        return not self.is_empty and self.lo == Number('-inf') and self.hi == Number('inf')
    
    @property
    def is_bounded(self):
        """
        Check whether both interval endpoints are finite.

        Returns
        -------
        bool
            True if non-empty with finite lower and upper bounds, False otherwise.
        """
        return not self.is_empty and self.lo != Number('-inf') and self.hi != Number('inf')

    @property
    def is_singleton(self):
        """
        Check whether the interval represents a single point.

        Returns
        -------
        bool
            True if non-empty and lower bound equals upper bound, False otherwise.
        """
        return not self.is_empty and self.lo == self.hi
    
    @property
    def width(self):
        """
        Compute the width of the interval with upward rounding.

        Returns
        -------
        Number
            Interval width, or NaN if empty or inf if unbounded.
        """
        if self.is_empty:
            return Number('nan')
        if not self.is_bounded:
            return Number('inf')
        with context(get_context()) as ctx:
            ctx.round = RoundUp
            return self.hi - self.lo
    
    @property
    def radius(self):
        """
        Compute the radius of a bounded interval with upward rounding.

        Returns
        -------
        Number
            Maximum distance from the midpoint to either endpoint, or NaN/inf.
        """
        if self.is_empty:
            return Number('nan')
        if not self.is_bounded:
            return Number('inf')

        m = self.midpoint
        with context(get_context(), round = RoundUp):
            d_lo = m - self.lo
            d_hi = self.hi - m
            return max(d_lo, d_hi)

    @property
    def midpoint(self):
        """
        Compute the midpoint of the interval.

        Returns
        -------
        Number
            Midpoint approximation, or NaN if empty.
        """
        if self.is_empty:
            return Number("nan")
        lo, hi = self.lo, self.hi
        if self.is_entire or (is_infinite(lo) and is_infinite(hi)):
            return Number(0)
        if is_infinite(lo):
            return -Number("0x1.FFFFFFFFFFFFFp1023")
        if is_infinite(hi):
            return Number("0x1.FFFFFFFFFFFFFp1023")
        if (lo < 0 and hi > 0) or (lo > 0 and hi < 0):
            return (lo + hi) / 2
        else:
            return lo + (hi - lo) / 2

    @property
    def magnitude(self):
        """
        Compute the magnitude (maximum absolute value) of the interval.

        Returns
        -------
        Number
            Maximum absolute endpoint value, or NaN if empty.
        """
        if self.is_empty:
            return Number("nan")
        return max(abs(self.lo), abs(self.hi))
    @property
    def mignitude(self):
        """
        Compute the mignitude (minimum absolute value) of the interval.

        Returns
        -------
        Number
            Minimum absolute value contained in the interval, or NaN if empty.
        """
        if self.is_empty:
            return Number("nan")
        if self.contains(0):
            return Number(0)
        
        return min(abs(self.lo), abs(self.hi))
    
    def contains(self, x):
        """
        Check whether a real value lies within the closed interval.

        Parameters
        ----------
        x : Number, float, or int
            Value to test for membership.

        Returns
        -------
        bool
            True if x is finite and within [lo, hi], False otherwise.
        """
        try:
            x = Number(x)
        except Exception:
            return False
        if self.is_empty:
            return False
        if is_infinite(x):
            return False
        return self.lo <= x <= self.hi

    def subset(self, other):
        """
        Check whether this interval is a subset of another interval.

        Parameters
        ----------
        other : Interval
            Candidate superset interval.

        Returns
        -------
        bool
            True if self is contained in other, False otherwise.
        """
        if not isinstance(other, Interval):
            return False
        if self.is_empty:
            return True
        if other.is_empty:
            return False
        return other.lo <= self.lo and other.hi >= self.hi
    
    def proper_subset(self, other):
        """
        Check whether this interval is a proper subset of another interval.

        Parameters
        ----------
        other : Interval
            Candidate strict superset interval.

        Returns
        -------
        bool
            True if self is a subset of other and not equal to it, False otherwise.
        """
        if not isinstance(other, Interval):
            return False
        return self.subset(other) and self != other
    
    def overlaps(self, other):
        """
        Check whether this interval shares any points with another interval.

        Parameters
        ----------
        other : Interval
            Interval to test for overlap.

        Returns
        -------
        bool
            True if both intervals are non-empty and intersect, False otherwise.
        """
        if not isinstance(other, Interval):
            return False
        if self.is_empty or other.is_empty:
            return False
        return max(other.lo, self.lo) <= min(self.hi, other.hi)

    def intersection(self, other):
        """
        Compute the set intersection of two intervals.

        Parameters
        ----------
        other : Interval
            Interval to intersect with.

        Returns
        -------
        Interval
            Common overlap interval, or empty interval if disjoint.
        """
        if not isinstance(other, Interval):
            return Interval(Number('nan'), Number('nan'))
        if self.is_empty or other.is_empty:
            return Interval.empty()
        return Interval(max(self.lo, other.lo), min(self.hi, other.hi))
    
    def hull(self, other):
        """
        Compute the interval hull (smallest enclosing interval) of two intervals.

        Parameters
        ----------
        other : Interval
            Second interval operand.

        Returns
        -------
        Interval
            Smallest interval containing both operands.
        """
        if not isinstance(other, Interval):
            return Interval(Number('nan'), Number('nan'))
        if self.is_empty:
            return other
        if other.is_empty:
            return self
        return Interval(min(self.lo, other.lo), max(self.hi, other.hi))
    
    @staticmethod
    def _fmt_bound(val):
        if is_zero(val):
            return Number(0)
        return val

    def __repr__(self):
        if self.is_empty:
            return "Interval.empty()"
        if self.is_entire:
            return "Interval.entire()"
        lo = self._fmt_bound(self.lo)
        hi = self._fmt_bound(self.hi)
        return f"Interval({self.lo}, {self.hi})"

    def __str__(self):
        if self.is_empty:
            return "[empty]"
        if self.is_entire:
            return "[entire]"
        lo = self._fmt_bound(self.lo)
        hi = self._fmt_bound(self.hi)
        return f"[{self.lo}, {self.hi}]"

    def disjoint(self, other):
        """
        Check whether two intervals have no points in common.

        Parameters
        ----------
        other : Interval
            Interval to test for disjointness.

        Returns
        -------
        bool
            True if the intervals do not overlap, False otherwise.
        """
        if not isinstance(other, Interval):
            return False
        return not self.overlaps(other)

    def interior_contains(self, x):
        """
        Check whether a value lies strictly inside the interval interior.

        Parameters
        ----------
        x : Number, float, or int
            Value to test for strict interior membership.

        Returns
        -------
        bool
            True if lo < x < hi, False otherwise.
        """
        try:
            x = Number(x)
        except:
            return False
        if self.is_empty:
            return False
        return self.lo < x < self.hi

    def interior(self, other):
        """
        Check whether this interval lies strictly inside the interior of another.

        Parameters
        ----------
        other : Interval
            Outer interval.

        Returns
        -------
        bool
            True if self is strictly inside other's bounds, False otherwise.
        """
        if not isinstance(other, Interval):
            return False
        if self.is_empty:
            return True
        if other.is_empty:
            return False
        if self.is_entire and other.is_entire:
            return True

        return other.lo < self.lo and self.hi < other.hi

    def precedes(self, other):
        """
        Check whether this interval precedes another interval.

        Parameters
        ----------
        other : Interval or object
            Interval or coercible value to compare against.

        Returns
        -------
        bool
            True if self.hi <= other.lo (or either is empty), False otherwise.
        """
        other = self._coerce(other)
        if self.is_empty or other.is_empty:
            return True
        return self.hi <= other.lo

    def meets(self, other):
        """
        Check whether two intervals touch at a single boundary point.

        Parameters
        ----------
        other : Interval
            Interval to test for boundary contact.

        Returns
        -------
        bool
            True if self.hi == other.lo or other.hi == self.lo, False otherwise.
        """
        if not isinstance(other, Interval):
            return False
        if self.is_empty or other.is_empty:
            return False
        return self.hi == other.lo or other.hi == self.lo

    def __add__(self, other):
        from .arithmetic import add
        other = self._coerce(other)
        return add(self, other)

    def __sub__(self, other):
        from .arithmetic import sub
        other = self._coerce(other)
        return sub(self, other)

    def __mul__(self, other):
        from .arithmetic import mul
        other = self._coerce(other)
        return mul(self, other)

    def __truediv__(self, other):
        from .arithmetic import div
        other = self._coerce(other)
        return div(self, other)

    def __neg__(self):
        if self.is_empty:
            return Interval.empty()
        return Interval(-self.hi, -self.lo)

    def __abs__(self):
        if self.is_empty:
            return Interval.empty()

        if self.lo >= 0:
            return self
        if self.hi <= 0:
            return Interval(-self.hi, -self.lo)
        return Interval(Number(0), Number(max(-self.lo, self.hi)))

    def __radd__(self, other):
        from .arithmetic import add
        other = self._coerce(other)
        return add(other, self)

    def __rsub__(self, other):
        from .arithmetic import sub
        other = self._coerce(other)
        return sub(other, self)

    def __rmul__(self, other):
        from .arithmetic import mul
        other = self._coerce(other)
        return mul(other, self)

    def __rtruediv__(self, other):
        from .arithmetic import div
        other = self._coerce(other)
        return div(other, self)
    
    @property
    def is_strictly_positive(self):
        """
        Check whether all values in the interval are strictly greater than zero.

        Returns
        -------
        bool
            True if non-empty and lower bound is greater than zero, False otherwise.
        """
        return not self.is_empty and self.lo > 0

    @property
    def is_strictly_negative(self):
        """
        Check whether all values in the interval are strictly less than zero.

        Returns
        -------
        bool
            True if non-empty and upper bound is less than zero, False otherwise.
        """
        return not self.is_empty and self.hi < 0
    
    @property
    def is_nonnegative(self):
        """
        Check whether all values in the interval are greater than or equal to zero.

        Returns
        -------
        bool
            True if non-empty and lower bound is at least zero, False otherwise.
        """
        return not self.is_empty and self.lo >= 0

    @property
    def is_nonpositive(self):
        """
        Check whether all values in the interval are less than or equal to zero.

        Returns
        -------
        bool
            True if non-empty and upper bound is at most zero, False otherwise.
        """
        return not self.is_empty and self.hi <= 0

    @property
    def contains_zero(self):
        """
        Check whether zero lies within the interval.

        Returns
        -------
        bool
            True if 0 is contained in the interval, False otherwise.
        """
        return self.contains(0)

    def __eq__(self, other):
        other = self._coerce(other)
        if self.is_empty and other.is_empty:
            return True
        return self.lo == other.lo and self.hi == other.hi
    
    def __lt__(self, other):
        other = self._coerce(other)
        if self.is_empty and other.is_empty:
            return True
        if self.is_empty or other.is_empty:
            return False
        return self.lo <= other.lo and self.hi <= other.hi

    def __gt__(self, other):
        if not isinstance(other, Interval):
            other = self._coerce(other)
        if self.is_empty or other.is_empty:
            return False
        return self.lo >= other.lo and self.hi >= other.hi

    def strictly_less_than(self, other):
        """
        Check whether both bounds of this interval are strictly less than another.

        Parameters
        ----------
        other : Interval or object
            Interval or coercible value to compare against.

        Returns
        -------
        bool
            True if self.lo < other.lo and self.hi < other.hi, False otherwise.
        """
        other = self._coerce(other)
        if self.is_empty and other.is_empty:
            return True
        if self.is_entire and other.is_entire:
            return True
        if other.is_empty or self.is_empty:
            return False
        return self.lo < other.lo and self.hi < other.hi

    def bisect(self):
        """
        Split the interval into two subintervals at its midpoint.

        Returns
        -------
        tuple of Interval
            Pair of intervals ``(left, right)`` meeting at ``self.midpoint``,
            or ``(Interval.empty(), Interval.empty())`` if empty.
        """
        if self.is_empty:
            return (Interval.empty(), Interval.empty())

        m = self.midpoint
        return (Interval(self.lo, m), Interval(m, self.hi))

    def inf_sub(self, other):
        """
        Subtract lower bounds with downward directed rounding.

        Parameters
        ----------
        other : Interval or object
            Interval or coercible value whose lower bound is subtracted.

        Returns
        -------
        Number
            Downward-rounded difference ``self.lo - other.lo``, or NaN if empty.
        """
        other = self._coerce(other)
        if self.is_empty or other.is_empty:
            return Number('nan')
        with context(get_context()) as ctx:
            ctx.round = RoundDown
            return self.lo - other.lo

    def sup_sub(self, other):
        """
        Subtract upper bounds with upward directed rounding.

        Parameters
        ----------
        other : Interval or object
            Interval or coercible value whose upper bound is subtracted.

        Returns
        -------
        Number
            Upward-rounded difference ``self.hi - other.hi``, or NaN if empty.
        """
        other = self._coerce(other)
        if self.is_empty or other.is_empty:
            return Number('nan')
        with context(get_context()) as ctx:
            ctx.round = RoundUp
            return self.hi - other.hi

    def strictly_precedes(self, other):
        """
        Check whether this interval lies strictly below another interval.

        Parameters
        ----------
        other : Interval or object
            Interval or coercible value to compare against.

        Returns
        -------
        bool
            True if self.hi < other.lo (or either is empty), False otherwise.
        """
        other = self._coerce(other)
        if self.is_empty or other.is_empty:
            return True
        return self.hi < other.lo

    def __neg__(self):
        if self.is_empty:
            return self
        if self.is_entire:
            return self
        return Interval(-self.hi, -self.lo)
    
    @property
    def inf(self):
        """
        Return the infimum (lower bound) of the interval.

        Returns
        -------
        Number
            Lower bound ``self.lo``.
        """
        return self.lo
    
    @property
    def sup(self):
        """
        Return the supremum (upper bound) of the interval.

        Returns
        -------
        Number
            Upper bound ``self.hi``.
        """
        return self.hi
