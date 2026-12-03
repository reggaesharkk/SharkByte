//! Isolated incremental packed GF(2) factor/query experiment; not a backend.
#![forbid(unsafe_code)]
use std::hint::black_box;
use std::time::Instant;

const MAX_N: usize = 1000;
const W: usize = 16;
const MAX_STEPS: usize = 12;
const MAX_QUERIES: usize = 128;
const WORK_LIMIT: usize = 256_000_000;
const SEED: u64 = 0xd1b5_4a32_64c8_193f;
type Bits = [u64; W];
const ZERO: Bits = [0; W];
type Status<T> = Result<T, &'static str>;

struct Work(usize);

impl Work {
    fn charge(&mut self, work: usize) -> Status<()> {
        self.0 = self.0.checked_add(work).ok_or("work overflow")?;
        if self.0 > WORK_LIMIT {
            return Err("cumulative work limit");
        }
        Ok(())
    }
}

fn set(v: &mut Bits, i: usize) {
    v[i / 64] |= 1 << (i % 64);
}

fn highest(v: &Bits, words: usize) -> Option<usize> {
    v[..words].iter().enumerate().rev().find_map(|(i, word)| {
        (*word != 0).then(|| i * 64 + 63 - word.leading_zeros() as usize)
    })
}

fn xor(lhs: &mut Bits, rhs: &Bits, words: usize) {
    for (a, b) in lhs[..words].iter_mut().zip(&rhs[..words]) {
        *a ^= *b;
    }
}

struct Pivot {
    column: Bits,
    witness: Bits,
}

struct Factor {
    n: usize,
    words: usize,
    pivots: Vec<Option<Pivot>>,
}

impl Factor {
    fn empty(n: usize) -> Status<Self> {
        if !(1..=MAX_N).contains(&n) {
            return Err("wire limit");
        }
        Ok(Self {
            n,
            words: n.div_ceil(64),
            pivots: std::iter::repeat_with(|| None).take(n).collect(),
        })
    }

    fn validate(&self, v: &Bits) -> Status<()> {
        if v[self.words..].iter().any(|&w| w != 0)
            || (self.n % 64 != 0 && v[self.words - 1] >> (self.n % 64) != 0)
        {
            return Err("noncanonical packed padding");
        }
        Ok(())
    }

    fn insert(&mut self, column: Bits, coordinate: usize, work: &mut Work) -> Status<usize> {
        if coordinate >= self.n {
            return Err("column limit");
        }
        work.charge(W)?;
        self.validate(&column)?;
        let mut value = column;
        let mut witness = ZERO;
        set(&mut witness, coordinate);
        loop {
            work.charge(3 * self.words)?;
            let lead = highest(&value, self.words).ok_or("dependent column")?;
            match &self.pivots[lead] {
                Some(old) => {
                    xor(&mut value, &old.column, self.words);
                    xor(&mut witness, &old.witness, self.words);
                }
                None => {
                    self.pivots[lead] = Some(Pivot { column: value, witness });
                    return Ok(lead);
                }
            }
        }
    }

    fn build(n: usize, columns: &[Bits], work: &mut Work) -> Status<Self> {
        if columns.len() > n {
            return Err("column limit");
        }
        let mut factor = Self::empty(n)?;
        for (i, &col) in columns.iter().enumerate() {
            factor.insert(col, i, work)?;
        }
        Ok(factor)
    }

    fn solve(&self, point: Bits, work: &mut Work) -> Status<Option<Bits>> {
        work.charge(W)?;
        self.validate(&point)?;
        let mut value = point;
        let mut witness = ZERO;
        loop {
            work.charge(3 * self.words)?;
            match highest(&value, self.words) {
                None => return Ok(Some(witness)),
                Some(lead) => match &self.pivots[lead] {
                    None => return Ok(None),
                    Some(old) => {
                        xor(&mut value, &old.column, self.words);
                        xor(&mut witness, &old.witness, self.words);
                    }
                },
            }
        }
    }

    fn batch(&self, points: &[Bits], work: &mut Work) -> Status<Vec<Option<Bits>>> {
        if points.is_empty() || points.len() > MAX_QUERIES {
            return Err("query-count limit");
        }
        points.iter().map(|&point| self.solve(point, work)).collect()
    }
}

struct Cache {
    columns: Vec<Bits>,
    factor: Factor,
}

impl Cache {
    fn empty(n: usize) -> Status<Self> {
        Ok(Self { columns: Vec::new(), factor: Factor::empty(n)? })
    }

    /// Returns false for exact prefix append/no-op; otherwise refactors and reports reset.
    fn advance(&mut self, columns: &[Bits], work: &mut Work) -> Status<bool> {
        if columns.len() > self.factor.n {
            return Err("column limit");
        }
        if columns.len() >= self.columns.len() {
            // Charge the complete strict prefix comparison, even on early mismatch.
            work.charge(W * self.columns.len())?;
            if columns.starts_with(&self.columns) {
                let mut written = Vec::with_capacity(columns.len() - self.columns.len());
                for (i, &column) in columns.iter().enumerate().skip(self.columns.len()) {
                    match self.factor.insert(column, i, work) {
                        Ok(pivot) => written.push(pivot),
                        Err(error) => {
                            for pivot in written {
                                self.factor.pivots[pivot] = None;
                            }
                            return Err(error);
                        }
                    }
                }
                self.columns.extend_from_slice(&columns[self.columns.len()..]);
                return Ok(false);
            }
        }
        // Keep the old epoch intact if a truncated or changed input cannot be factored.
        let replacement = Factor::build(self.factor.n, columns, work)?;
        self.columns.clear();
        self.columns.extend_from_slice(columns);
        self.factor = replacement;
        Ok(true)
    }
}

struct Random(u64);
impl Random {
    fn next(&mut self) -> u64 {
        let mut v = self.0;
        v ^= v << 13;
        v ^= v >> 7;
        v ^= v << 17;
        self.0 = v;
        v
    }

    fn shuffle<T>(&mut self, slice: &mut [T]) {
        for i in (1..slice.len()).rev() {
            slice.swap(i, (self.next() % (i as u64 + 1)) as usize);
        }
    }
}

struct Step {
    label: &'static str,
    columns: Vec<Bits>,
    points: Vec<Bits>,
    expected: Vec<Option<Bits>>,
    reset: bool,
}

struct Case {
    label: &'static str,
    n: usize,
    steps: Vec<Step>,
}

fn basis(n: usize, rank: usize, rng: &mut Random) -> Status<Vec<Bits>> {
    if n > MAX_N || rank >= n {
        return Err("fixture bounds");
    }
    let mut permutation: Vec<_> = (0..n - 1).collect();
    rng.shuffle(&mut permutation);  // reserve wire n-1 for negative queries
    let mut basis = Vec::with_capacity(rank);
    for i in 0..rank {
        let mut col = ZERO;
        for &wire in &permutation[..i] {
            if rng.next() & 1 != 0 {
                set(&mut col, wire);
            }
        }
        set(&mut col, permutation[i]);
        basis.push(col);
    }
    rng.shuffle(&mut basis);  // forces collisions; independence is preserved
    Ok(basis)
}

fn step(label: &'static str, n: usize, columns: &[Bits], reset: bool, rng: &mut Random) -> Status<Step> {
    let mut points = Vec::with_capacity(64);
    let mut expected = Vec::with_capacity(64);
    for i in 0..64 {
        let mut witness = ZERO;
        let mut point = ZERO;
        for (j, col) in columns.iter().enumerate() {
            if rng.next() & 1 != 0 {
                set(&mut witness, j);
                xor(&mut point, col, n.div_ceil(64));
            }
        }
        if i % 8 == 7 {
            set(&mut point, n - 1);
            expected.push(None);
        } else {
            expected.push(Some(witness));
        }
        points.push(point);
    }
    Ok(Step { label, columns: columns.to_vec(), points, expected, reset })
}

fn fixtures() -> Status<Vec<Case>> {
    let mut rng = Random(SEED);
    let small = basis(100, 96, &mut rng)?;
    let growing = basis(1000, 896, &mut rng)?;
    let reset = basis(1000, 768, &mut rng)?;
    let mut fixed_rank = reset[..768].to_vec();
    fixed_rank.rotate_left(1);  // same span, changed coordinate contract
    Ok(vec![
        Case { label: "grow100", n: 100, steps: vec![
            step("start", 100, &small[..16], false, &mut rng)?,
            step("append1", 100, &small[..32], false, &mut rng)?,
            step("append2", 100, &small[..64], false, &mut rng)?,
            step("append3", 100, &small, false, &mut rng)?,
        ] },
        Case { label: "grow1000", n: 1000, steps: vec![
            step("start", 1000, &growing[..128], false, &mut rng)?,
            step("append1", 1000, &growing[..256], false, &mut rng)?,
            step("append2", 1000, &growing[..512], false, &mut rng)?,
            step("append3", 1000, &growing[..768], false, &mut rng)?,
            step("append4", 1000, &growing, false, &mut rng)?,
        ] },
        Case { label: "churn1000", n: 1000, steps: vec![
            step("start", 1000, &growing[..128], false, &mut rng)?,
            step("append1", 1000, &growing[..256], false, &mut rng)?,
            step("append2", 1000, &growing[..512], false, &mut rng)?,
            step("reset_shrink_mutate", 1000, &reset[..320], true, &mut rng)?,
            step("append_after_reset1", 1000, &reset[..512], false, &mut rng)?,
            step("append_after_reset2", 1000, &reset, false, &mut rng)?,
            step("reset_same_rank_order", 1000, &fixed_rank, true, &mut rng)?,
        ] },
    ])
}

fn run_case(case: &Case, incremental: bool) -> Status<Vec<(u128, u128, usize, usize)>> {
    if case.steps.len() > MAX_STEPS {
        return Err("transition limit");
    }
    let mut work = Work(0);
    let mut cached = Cache::empty(case.n)?;
    let mut times = Vec::with_capacity(case.steps.len());
    for step in &case.steps {
        let start_work = work.0;
        let began = Instant::now();
        let fresh;
        let factor = if incremental {
            let reset = cached.advance(black_box(&step.columns), &mut work)?;
            if reset != step.reset {
                return Err("unexpected transition decision");
            }
            &cached.factor
        } else {
            fresh = Factor::build(case.n, black_box(&step.columns), &mut work)?;
            &fresh
        };
        let transition_ns = began.elapsed().as_nanos();
        let transition_work = work.0 - start_work;
        let query_started = Instant::now();
        let answers = black_box(factor).batch(black_box(&step.points), &mut work)?;
        let queries_ns = query_started.elapsed().as_nanos();
        let query_work = work.0 - start_work - transition_work;
        if answers != step.expected {
            return Err("coordinate witnesses differ from known construction");
        }
        times.push((transition_ns, queries_ns, transition_work, query_work));
    }
    Ok(times)
}

fn run() -> Status<()> {
    let mut args = std::env::args().skip(1);
    let repeats = match args.next().as_deref() {
        None | Some("--check-only") => 0,
        Some("--repeats") => args.next().ok_or("missing repeat count")?.parse::<usize>()
            .ok().filter(|r| (1..=31).contains(r)).ok_or("repeat count outside 1..31")?,
        _ => return Err("use --check-only or --repeats COUNT"),
    };
    if args.next().is_some() {
        return Err("unexpected argument");
    }
    let cases = fixtures()?;
    if repeats > 0 {
        println!("case,step,n,rank,queries,mode,transition,sample,transition_ns,query_ns,transition_work,query_work");
    }
    for case in &cases {
        run_case(case, true)?;
        run_case(case, false)?;
        for sample in 0..repeats {
            for inc in if sample % 2 == 0 { [true, false] } else { [false, true] } {
                let times = run_case(case, inc)?;
                for (i, (factor_ns, query_ns, factor_work, query_work)) in times.into_iter().enumerate() {
                    let step = &case.steps[i];
                    println!("{},{},{},{},{},{},{},{},{},{},{},{}",
                        case.label, step.label, case.n, step.columns.len(), step.points.len(),
                        if inc { "incremental" } else { "rebuild" },
                        if !inc { "rebuild" } else if step.reset { "reset" } else { "append" },
                        sample, factor_ns, query_ns, factor_work, query_work);
                }
            }
        }
    }
    if repeats == 0 {
        println!("PASS: {} workloads, {} transitions, {} witnesses per mode", cases.len(),
                 cases.iter().map(|c| c.steps.len()).sum::<usize>(),
                 cases.iter().flat_map(|c| &c.steps).map(|s| s.points.len()).sum::<usize>());
    }
    Ok(())
}

fn main() {
    if let Err(message) = run() {
        eprintln!("incremental affine: {message}");
        std::process::exit(2);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn unit(wire: usize) -> Bits {
        let mut point = ZERO;
        set(&mut point, wire);
        point
    }

    #[test]
    fn witnesses_follow_order_after_reset() {
        let (a, b) = (unit(0), unit(64));
        let mut work = Work(0);
        let mut cache = Cache::empty(65).unwrap();
        assert!(!cache.advance(&[a], &mut work).unwrap());
        assert_eq!(cache.factor.solve(b, &mut work).unwrap(), None);
        assert!(!cache.advance(&[a, b], &mut work).unwrap());
        let original = cache.factor.solve(b, &mut work).unwrap();
        assert_eq!(original, Some(unit(1)));
        assert!(cache.advance(&[b, a], &mut work).unwrap());
        assert_eq!(cache.factor.solve(b, &mut work).unwrap(), Some(unit(0)));
        assert_ne!(cache.factor.solve(b, &mut work).unwrap(), original);
        assert!(cache.advance(&[a], &mut work).unwrap());
        assert_eq!(cache.factor.solve(b, &mut work).unwrap(), None);
    }

    #[test]
    fn failed_append_and_reset_leave_previous_epoch_live() {
        let (a, b, c) = (unit(0), unit(1), unit(2));
        let mut work = Work(0);
        let mut cache = Cache::empty(4).unwrap();
        cache.advance(&[a], &mut work).unwrap();
        assert_eq!(cache.advance(&[a, b, a], &mut work), Err("dependent column"));
        assert_eq!(cache.factor.solve(b, &mut work).unwrap(), None);
        assert_eq!(cache.advance(&[c, c], &mut work), Err("dependent column"));
        assert_eq!(cache.factor.solve(c, &mut work).unwrap(), None);
        let mut exhausted = Work(WORK_LIMIT);
        assert_eq!(cache.advance(&[a, b], &mut exhausted), Err("cumulative work limit"));
        assert_eq!(cache.factor.solve(a, &mut work).unwrap(), Some(unit(0)));
        assert!(!cache.advance(&[a, b], &mut work).unwrap());
    }

    #[test]
    fn malformed_bounds_refused() {
        let mut work = Work(0);
        assert!(Cache::empty(0).is_err());
        assert!(Cache::empty(MAX_N + 1).is_err());
        let mut cache = Cache::empty(65).unwrap();
        assert_eq!(cache.advance(&[unit(65)], &mut work), Err("noncanonical packed padding"));
        assert_eq!(cache.factor.batch(&[ZERO; MAX_QUERIES + 1], &mut work), Err("query-count limit"));
        assert_eq!(cache.factor.solve(unit(65), &mut work), Err("noncanonical packed padding"));
    }

    #[test]
    fn growth_and_churn_controls() {
        for case in fixtures().unwrap() {
            run_case(&case, true).unwrap();
            run_case(&case, false).unwrap();
        }
    }
}
