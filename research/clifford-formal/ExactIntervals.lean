import Std

/-!
Exact arithmetic lemmas for the experimental real ideal-state verifier.
The square-root interval is represented by exact integer cross-products; no
real-number library, Python binary64 refinement, or implementation proof is
imported.
-/

namespace SharkByte.ExactIntervals

/-- Mathematical specification of the floor returned by an integer square root. -/
def FloorSqrt (value floor : Nat) : Prop :=
  floor * floor ≤ value ∧ value < (floor + 1) * (floor + 1)

theorem floorSqrt_unique {value x y : Nat}
    (hx : FloorSqrt value x) (hy : FloorSqrt value y) : x = y := by
  by_cases hxy : x ≤ y
  · by_cases he : x = y
    · exact he
    · have hle : x + 1 ≤ y := by omega
      have hs := Nat.mul_le_mul hle hle
      have hl := hx.2
      have hh := hy.1
      omega
  · have hle : y + 1 ≤ x := by omega
    have hs := Nat.mul_le_mul hle hle
    have hl := hy.2
    have hh := hx.1
    omega

/-- Nonnegative dyadic endpoints lo/(2^bits), hi/(2^bits) bound the nonnegative
square-root cut; comparisons with the radicand are cross-multiplied. -/
def SqrtBracket (radicand bits lo hi : Nat) : Prop :=
  lo ≤ hi ∧
    lo * lo ≤ radicand * ((2 ^ bits) * (2 ^ bits)) ∧
    radicand * ((2 ^ bits) * (2 ^ bits)) < hi * hi

theorem scaled_sqrt_bracket {radicand bits lo : Nat}
    (h : FloorSqrt (radicand * ((2 ^ bits) * (2 ^ bits))) lo) :
    SqrtBracket radicand bits lo (lo + 1) :=
  ⟨Nat.le_add_right lo 1, h.1, h.2⟩

def sqrt2Lo : Nat := 481231938336009023090067544955250113854

theorem sqrt2_floor_128 : FloorSqrt (2 * ((2 ^ 128) * (2 ^ 128))) sqrt2Lo := by
  unfold FloorSqrt sqrt2Lo
  decide

theorem sqrt2_bracket_128 : SqrtBracket 2 128 sqrt2Lo (sqrt2Lo + 1) :=
  scaled_sqrt_bracket sqrt2_floor_128

private theorem nat_square_lt {a b : Nat} (h : a < b) : a * a < b * b := by
  have hb : 0 < b := by omega
  calc
    a * a ≤ b * a := Nat.mul_le_mul (Nat.le_of_lt h) (Nat.le_refl a)
    _ < b * b := Nat.mul_lt_mul_of_pos_left h hb

/-- A nonnegative rational probe a/b below the lower endpoint is strictly below
the square-root cut. The conclusion compares a²/b² with the radicand. -/
theorem rational_below_sqrt_lower {radicand bits lo hi a b : Nat}
    (bracket : SqrtBracket radicand bits lo hi)
    (cross : a * 2 ^ bits < lo * b) :
    a * a < radicand * (b * b) := by
  have hcross := nat_square_lt cross
  have hupper := Nat.mul_le_mul bracket.2.1 (Nat.le_refl (b * b))
  apply Nat.lt_of_mul_lt_mul_right (a := 2 ^ bits * 2 ^ bits)
  calc
    (a * a) * (2 ^ bits * 2 ^ bits) =
        (a * 2 ^ bits) * (a * 2 ^ bits) := by ac_rfl
    _ < (lo * b) * (lo * b) := hcross
    _ = (lo * lo) * (b * b) := by ac_rfl
    _ ≤ (radicand * (2 ^ bits * 2 ^ bits)) * (b * b) := hupper
    _ = _ := by ac_rfl

/-- A nonnegative rational probe at or above the upper endpoint is strictly
above the square-root cut. The denominator is positive. -/
theorem rational_above_sqrt_upper {radicand bits lo hi a b : Nat}
    (bracket : SqrtBracket radicand bits lo hi)
    (denominator_pos : 0 < b)
    (cross : hi * b ≤ a * 2 ^ bits) :
    radicand * (b * b) < a * a := by
  have hcross := Nat.mul_le_mul cross cross
  have hl := Nat.mul_lt_mul_of_pos_right bracket.2.2 (Nat.mul_pos denominator_pos denominator_pos)
  apply Nat.lt_of_mul_lt_mul_right (a := 2 ^ bits * 2 ^ bits)
  calc
    (radicand * (b * b)) * (2 ^ bits * 2 ^ bits) =
        (radicand * (2 ^ bits * 2 ^ bits)) * (b * b) := by ac_rfl
    _ < (hi * hi) * (b * b) := hl
    _ = (hi * b) * (hi * b) := by ac_rfl
    _ ≤ (a * 2 ^ bits) * (a * 2 ^ bits) := hcross
    _ = _ := by ac_rfl

theorem mul_endpoints_nonnegative {lo root hi n : Int}
    (hlo : lo ≤ root) (hhi : root ≤ hi) (hn : 0 ≤ n) :
    n * lo ≤ n * root ∧ n * root ≤ n * hi :=
  ⟨Int.mul_le_mul_of_nonneg_left hlo hn, Int.mul_le_mul_of_nonneg_left hhi hn⟩

theorem mul_endpoints_nonpositive {lo root hi n : Int}
    (hlo : lo ≤ root) (hhi : root ≤ hi) (hn : n ≤ 0) :
    n * hi ≤ n * root ∧ n * root ≤ n * lo :=
  ⟨Int.mul_le_mul_of_nonpos_left hn hhi, Int.mul_le_mul_of_nonpos_left hn hlo⟩

theorem mul_endpoints_either_sign {lo root hi n : Int}
    (hlo : lo ≤ root) (hhi : root ≤ hi) :
    min (n * lo) (n * hi) ≤ n * root ∧ n * root ≤ max (n * lo) (n * hi) := by
  by_cases hn : 0 ≤ n
  · have h := mul_endpoints_nonnegative hlo hhi hn
    exact ⟨Int.le_trans (Int.min_le_left _ _) h.1, Int.le_trans h.2 (Int.le_max_right _ _)⟩
  · have hn' : n ≤ 0 := by omega
    have h := mul_endpoints_nonpositive hlo hhi hn'
    exact ⟨Int.le_trans (Int.min_le_right _ _) h.1, Int.le_trans h.2 (Int.le_max_left _ _)⟩

/-- Signed multiplier on rational probes, expressed without division. -/
theorem mul_rational_endpoints {lo hi numerator denominator n : Int}
    (hd : 0 < denominator)
    (hl : lo * denominator ≤ numerator)
    (hh : numerator ≤ hi * denominator) :
    min (n * lo) (n * hi) * denominator ≤ n * numerator ∧
      n * numerator ≤ max (n * lo) (n * hi) * denominator := by
  have hd' := Int.le_of_lt hd
  by_cases hn : 0 ≤ n
  · have h := mul_endpoints_nonnegative hl hh hn
    simp only [← Int.mul_assoc] at h
    exact ⟨Int.le_trans (Int.mul_le_mul_of_nonneg_right (Int.min_le_left _ _) hd') h.1,
      Int.le_trans h.2 (Int.mul_le_mul_of_nonneg_right (Int.le_max_right _ _) hd')⟩
  · have hn' : n ≤ 0 := by omega
    have h := mul_endpoints_nonpositive hl hh hn'
    simp only [← Int.mul_assoc] at h
    exact ⟨Int.le_trans (Int.mul_le_mul_of_nonneg_right (Int.min_le_right _ _) hd') h.1,
      Int.le_trans h.2 (Int.mul_le_mul_of_nonneg_right (Int.le_max_left _ _) hd')⟩

/-- Integer denominator 2^bits. -/
def twoPow (bits : Nat) : Int := (2 : Int) ^ bits

theorem twoPow_pos (bits : Nat) : 0 < twoPow bits :=
  Int.pow_pos (by decide : (0 : Int) < 2)

theorem twoPow_add (a b : Nat) : twoPow (a + b) = twoPow a * twoPow b := by
  induction b with
  | zero => simp [twoPow]
  | succ b ih =>
    rw [Nat.add_succ]
    change (2 : Int) ^ (a + b + 1) = (2 : Int) ^ a * (2 : Int) ^ (b + 1)
    rw [Int.pow_succ, Int.pow_succ, ← Int.mul_assoc]
    exact congrArg (fun x : Int => x * 2) ih

/-- Align a dyadic numerator to a finer common denominator. -/
def align (value : Int) (bits target : Nat) : Int :=
  value * twoPow (target - bits)

theorem align_exact {bits target : Nat} (value : Int) (h : bits ≤ target) :
    align value bits target * twoPow bits = value * twoPow target := by
  rw [align, Int.mul_assoc, ← twoPow_add]
  have heq : target - bits + bits = target := by omega
  rw [heq]

theorem align_trans {first middle target : Nat} (value : Int)
    (hlo : first ≤ middle) (hhi : middle ≤ target) :
    align (align value first middle) middle target = align value first target := by
  unfold align
  rw [Int.mul_assoc, ← twoPow_add]
  rw [show middle - first + (target - middle) = target - first by omega]

theorem align_order {a b : Int} (bits target : Nat) (h : a ≤ b) :
    align a bits target ≤ align b bits target :=
  Int.mul_le_mul_of_nonneg_right h (Int.le_of_lt (twoPow_pos _))

theorem align_square {bits target : Nat} (value : Int) (h : bits ≤ target) :
    align (value * value) (2 * bits) (2 * target) =
      align value bits target * align value bits target := by
  have heq : 2 * target - 2 * bits = target - bits + (target - bits) := by omega
  rw [align, heq, twoPow_add, align]
  ac_rfl

theorem align_linear (x y : Int) (bits target : Nat) :
    align (x + y) bits target = align x bits target + align y bits target := by
  unfold align
  exact Int.add_mul _ _ _

/-- Aligning two stored numerators and summing preserves their exact fractions. -/
theorem align_add_exact (a b : Int) {abits bbits target : Nat}
    (ha : abits ≤ target) (hb : bbits ≤ target) :
    (align a abits target + align b bbits target) * (twoPow abits * twoPow bbits) =
      (a * twoPow bbits + b * twoPow abits) * twoPow target := by
  simp only [Int.add_mul]
  have haa :
      align a abits target * (twoPow abits * twoPow bbits) =
        a * twoPow bbits * twoPow target := by
    calc
      _ = (align a abits target * twoPow abits) * twoPow bbits := by ac_rfl
      _ = a * twoPow target * twoPow bbits := by rw [align_exact a ha]
      _ = _ := by ac_rfl
  have hbb :
      align b bbits target * (twoPow abits * twoPow bbits) =
        b * twoPow abits * twoPow target := by
    calc
      _ = (align b bbits target * twoPow bbits) * twoPow abits := by ac_rfl
      _ = b * twoPow target * twoPow abits := by rw [align_exact b hb]
      _ = _ := by ac_rfl
  rw [haa, hbb]

/-- One normalization accumulation step for a component dyadic, in either
denominator alignment branch. Existing norm denominator exponent is s. -/
theorem norm_accumulate_exact (norm value : Int) (s k : Nat) :
    let target := max s (2 * k)
    (align norm s target + align (value * value) (2 * k) target) *
        (twoPow s * (twoPow k * twoPow k)) =
      (norm * (twoPow k * twoPow k) + (value * value) * twoPow s) * twoPow target := by
  dsimp
  have h : twoPow (2 * k) = twoPow k * twoPow k := by
    rw [show 2 * k = k + k by omega, twoPow_add]
  have hnorm : s ≤ max s (2 * k) := Nat.le_max_left _ _
  have hval : 2 * k ≤ max s (2 * k) := Nat.le_max_right _ _
  simpa only [h] using align_add_exact norm (value * value) hnorm hval

/-- Both branches of the normalization update use the larger exponent. -/
def normPush (acc value : Int × Nat) : Int × Nat :=
  let bits := max acc.2 (2 * value.2)
  (align acc.1 acc.2 bits + align (value.1 * value.1) (2 * value.2) bits, bits)

def normFold (acc : Int × Nat) : List (Int × Nat) → Int × Nat
  | [] => acc
  | value :: rest => normFold (normPush acc value) rest

def squaresAt (target : Nat) : List (Int × Nat) → Int
  | [] => 0
  | value :: rest => align (value.1 * value.1) (2 * value.2) target + squaresAt target rest

/-- Arbitrary finite normalization fold agrees with summing exact integer
squares on a common finer dyadic grid. -/
theorem norm_fold_exact (values : List (Int × Nat)) (acc : Int × Nat) (target : Nat)
    (hacc : acc.2 ≤ target) (hvalues : ∀ value ∈ values, 2 * value.2 ≤ target) :
    let result := normFold acc values
    result.2 ≤ target ∧
      align result.1 result.2 target = align acc.1 acc.2 target + squaresAt target values := by
  induction values generalizing acc with
  | nil => simpa [normFold, squaresAt] using hacc
  | cons value rest ih =>
    have hv := hvalues value (List.mem_cons_self)
    let next := normPush acc value
    have hn : next.2 ≤ target := Nat.max_le.mpr ⟨hacc, hv⟩
    have ht := ih next hn (fun v hv' => hvalues v (List.mem_cons_of_mem _ hv'))
    have hstep : align next.1 next.2 target =
        align acc.1 acc.2 target + align (value.1 * value.1) (2 * value.2) target := by
      have h1 : acc.2 ≤ next.2 := Nat.le_max_left _ _
      have h2 : 2 * value.2 ≤ next.2 := Nat.le_max_right _ _
      change align (align acc.1 acc.2 next.2 + align (value.1 * value.1) (2 * value.2) next.2)
        next.2 target = _
      rw [align_linear, align_trans _ h1 hn, align_trans _ h2 hn]
    change (normFold next rest).2 ≤ target ∧
      align (normFold next rest).1 (normFold next rest).2 target =
        align acc.1 acc.2 target +
          (align (value.1 * value.1) (2 * value.2) target + squaresAt target rest)
    exact ⟨ht.1, by rw [ht.2, hstep, Int.add_assoc]⟩

def absZ (value : Int) : Int := max value (-value)

def endpointError (candidate lo hi : Int) : Int :=
  max (absZ (candidate - lo)) (absZ (candidate - hi))

private theorem absZ_bounds (value : Int) :
    value ≤ absZ value ∧ -value ≤ absZ value :=
  ⟨Int.le_max_left _ _, Int.le_max_right _ _⟩

/-- Endpoint error is unchanged if a negative numerator reverses the endpoints. -/
theorem endpoint_error_swap (candidate lo hi : Int) :
    endpointError candidate lo hi = endpointError candidate hi lo := by
  unfold endpointError
  exact Int.max_comm _ _

/-- Linear containment at the common scale. Endpoints may be in either order. -/
theorem endpoint_error_encloses (candidate lo hi : Int) :
    candidate - endpointError candidate lo hi ≤ min lo hi ∧
      max lo hi ≤ candidate + endpointError candidate lo hi := by
  have h1 : absZ (candidate - lo) ≤ endpointError candidate lo hi := Int.le_max_left _ _
  have h2 : absZ (candidate - hi) ≤ endpointError candidate lo hi := Int.le_max_right _ _
  have h3 := absZ_bounds (candidate - lo)
  have h4 := absZ_bounds (candidate - hi)
  constructor
  · apply Int.le_min.mpr
    omega
  · apply Int.max_le.mpr
    omega

/-- Rational comparison points with any positive denominator inherit the
enclosure. This does not require rounding such a point to a grid integer. -/
theorem endpoint_error_rational {candidate lo hi numerator denominator : Int}
    (hd : 0 < denominator)
    (hl : min lo hi * denominator ≤ numerator)
    (hh : numerator ≤ max lo hi * denominator) :
    absZ (candidate * denominator - numerator) ≤
      endpointError candidate lo hi * denominator := by
  have h := endpoint_error_encloses candidate lo hi
  have hlow := Int.mul_le_mul_of_nonneg_right h.1 (Int.le_of_lt hd)
  have hhigh := Int.mul_le_mul_of_nonneg_right h.2 (Int.le_of_lt hd)
  rw [Int.sub_mul] at hlow
  rw [Int.add_mul] at hhigh
  apply Int.max_le.mpr
  omega

/-- Acceptance checks the bound / 2^scale ≤ 1/toleranceDenominator by exact
multiplication, and transfers it monotonically to any enclosed grid error. -/
theorem acceptance_monotone {err bound toleranceDenominator : Int} {scale : Nat}
    (he : err ≤ bound) (hd : 0 ≤ toleranceDenominator)
    (accepted : bound * toleranceDenominator ≤ twoPow scale) :
    err * toleranceDenominator ≤ twoPow scale :=
  Int.le_trans (Int.mul_le_mul_of_nonneg_right he hd) accepted

theorem endpoint_acceptance_rational
    {candidate lo hi numerator denominator toleranceDenominator : Int} {scale : Nat}
    (hd : 0 < denominator) (ht : 0 < toleranceDenominator)
    (hl : min lo hi * denominator ≤ numerator)
    (hh : numerator ≤ max lo hi * denominator)
    (accepted : endpointError candidate lo hi * toleranceDenominator ≤ twoPow scale) :
    absZ (candidate * denominator - numerator) * toleranceDenominator ≤
      twoPow scale * denominator := by
  have he := endpoint_error_rational (candidate := candidate) hd hl hh
  have h1 := Int.mul_le_mul_of_nonneg_right he (Int.le_of_lt ht)
  have h2 := Int.mul_le_mul_of_nonneg_right accepted (Int.le_of_lt hd)
  calc
    _ ≤ (endpointError candidate lo hi * denominator) * toleranceDenominator := h1
    _ = (endpointError candidate lo hi * toleranceDenominator) * denominator := by ac_rfl
    _ ≤ _ := h2

/-- The normalized squared-error test subtracts the numerator of 1 at the
accumulator's own exponent, not a rounded floating-point norm. -/
theorem norm_acceptance_aligned {norm toleranceDenominator : Int}
    {bits target : Nat}
    (h : bits ≤ target)
    (accepted : absZ (norm - twoPow bits) * toleranceDenominator ≤ twoPow bits) :
    absZ (align norm bits target - twoPow target) * toleranceDenominator ≤
      twoPow target := by
  have heq : twoPow target = twoPow bits * twoPow (target - bits) := by
    rw [← twoPow_add, show bits + (target - bits) = target by omega]
  have hdiff :
      align norm bits target - twoPow target =
        (norm - twoPow bits) * twoPow (target - bits) := by
    unfold align
    rw [Int.sub_mul, ← heq]
  have hprop :=
    Int.mul_le_mul_of_nonneg_right accepted (Int.le_of_lt (twoPow_pos (target - bits)))
  rw [hdiff, heq]
  unfold absZ
  rw [show max ((norm - twoPow bits) * twoPow (target - bits))
      (-((norm - twoPow bits) * twoPow (target - bits))) =
      absZ (norm - twoPow bits) * twoPow (target - bits) from by
    rw [← Int.neg_mul]
    unfold absZ
    by_cases hn : 0 ≤ norm - twoPow bits
    · rw [Int.max_eq_left (by omega : -(norm - twoPow bits) ≤ norm - twoPow bits)]
      exact Int.max_eq_left (Int.mul_le_mul_of_nonneg_right
        (by omega : -(norm - twoPow bits) ≤ norm - twoPow bits)
        (Int.le_of_lt (twoPow_pos _)))
    · rw [Int.max_eq_right (by omega : norm - twoPow bits ≤ -(norm - twoPow bits))]
      exact Int.max_eq_right (Int.mul_le_mul_of_nonneg_right
        (by omega : norm - twoPow bits ≤ -(norm - twoPow bits))
        (Int.le_of_lt (twoPow_pos _)))]
  calc
    _ = (absZ (norm - twoPow bits) * toleranceDenominator) * twoPow (target - bits) := by
      ac_rfl
    _ ≤ _ := hprop

#print axioms floorSqrt_unique
#print axioms scaled_sqrt_bracket
#print axioms sqrt2_floor_128
#print axioms sqrt2_bracket_128
#print axioms rational_below_sqrt_lower
#print axioms rational_above_sqrt_upper
#print axioms mul_endpoints_nonnegative
#print axioms mul_endpoints_nonpositive
#print axioms mul_endpoints_either_sign
#print axioms mul_rational_endpoints
#print axioms twoPow_pos
#print axioms twoPow_add
#print axioms align_exact
#print axioms align_trans
#print axioms align_order
#print axioms align_square
#print axioms align_linear
#print axioms align_add_exact
#print axioms norm_accumulate_exact
#print axioms norm_fold_exact
#print axioms endpoint_error_swap
#print axioms endpoint_error_encloses
#print axioms endpoint_error_rational
#print axioms acceptance_monotone
#print axioms endpoint_acceptance_rational
#print axioms norm_acceptance_aligned

end SharkByte.ExactIntervals
