//! Offline SCWR/SCWS packed Clifford witness producer; not a verifier or backend.
#![forbid(unsafe_code)]

use std::io::{self, Read, Write};
type Result<T> = std::result::Result<T, &'static str>;
const WORDS: usize = 16;
const MAX_N: usize = 1000;
const MAX_GATES: usize = 4096;
const MAX_H: usize = 1024;
const MAX_QUERIES: usize = 32;
const MAX_INPUT: usize = 256 * 1024;
const MAX_OUTPUT: usize = 2 * 1024 * 1024;
const MAX_WORK: usize = 16_000_000;

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
struct Bits([u64; WORDS]);
const ZERO: Bits = Bits([0; WORDS]);

impl Bits {
    fn one(bit: usize) -> Self {
        let mut result = ZERO;
        result.set(bit);
        result
    }

    fn set(&mut self, bit: usize) {
        self.0[bit / 64] |= 1 << (bit % 64);
    }

    fn get(&self, bit: usize) -> bool {
        (self.0[bit / 64] >> (bit % 64)) & 1 != 0
    }

    fn flip(&mut self, bit: usize) {
        self.0[bit / 64] ^= 1 << (bit % 64);
    }

    fn highest(&self) -> Option<usize> {
        self.0.iter().enumerate().rev().find_map(|(i, w)| {
            (*w != 0).then(|| 64 * i + 63 - w.leading_zeros() as usize)
        })
    }

    fn low(&self) -> Option<usize> {
        self.0.iter().enumerate().find_map(|(i, w)| {
            (*w != 0).then(|| 64 * i + w.trailing_zeros() as usize)
        })
    }

    fn indices(self) -> impl Iterator<Item = usize> {
        self.0.into_iter().enumerate().flat_map(|(i, mut word)| {
            std::iter::from_fn(move || {
                if word == 0 {
                    return None;
                }
                let bit = word.trailing_zeros() as usize;
                word &= word - 1;
                Some(i * 64 + bit)
            })
        })
    }

    fn omit(self, bit: usize) -> Self {
        let word = bit / 64;
        let low = (1_u64 << (bit % 64)) - 1;
        let mut result = self;
        for i in word..WORDS {
            let carry = if i + 1 == WORDS { 0 } else { self.0[i + 1] << 63 };
            result.0[i] = (self.0[i] >> 1) | carry;
        }
        result.0[word] = (self.0[word] & low) | (result.0[word] & !low);
        result
    }

    fn keep_upper(&mut self, bit: usize) {
        let word = bit / 64;
        self.0[..word].fill(0);
        self.0[word] &= if bit % 64 == 63 { 0 } else { u64::MAX << (bit % 64 + 1) };
    }

    fn xor(&mut self, other: Self) {
        for (a, b) in self.0.iter_mut().zip(other.0) {
            *a ^= b;
        }
    }

    fn and(self, other: Self) -> Self {
        Self(std::array::from_fn(|i| self.0[i] & other.0[i]))
    }

    fn or(&mut self, other: Self) {
        for (a, b) in self.0.iter_mut().zip(other.0) {
            *a |= b;
        }
    }

    fn dot(self, other: Self) -> bool {
        self.0.iter().zip(other.0).fold(0_u64, |acc, (a, b)| acc ^ (a & b)).count_ones()
            & 1 != 0
    }
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
enum Gate {
    H(usize),
    X(usize),
    Z(usize),
    Cx(usize, usize),
}

#[derive(Clone, Eq, PartialEq)]
struct Query {
    wires: Vec<usize>,
    outcome: Bits,
}

struct Request {
    request_sha256: [u8; 32],
    n: usize,
    basis: Bits,
    gates: Vec<Gate>,
    amplitudes: Vec<Bits>,
    probabilities: Vec<Query>,
}

struct Reader<'a> {
    data: &'a [u8],
    at: usize,
}

impl<'a> Reader<'a> {
    fn take(&mut self, n: usize) -> Result<&'a [u8]> {
        let bytes = self.data.get(self.at..self.at + n).ok_or("truncated SCWR input")?;
        self.at += n;
        Ok(bytes)
    }

    fn byte(&mut self) -> Result<u8> {
        Ok(self.take(1)?[0])
    }

    fn number(&mut self) -> Result<usize> {
        let data = self.take(2)?;
        Ok(u16::from_le_bytes([data[0], data[1]]) as usize)
    }

    fn bits(&mut self, bytes: usize, limit: usize) -> Result<Bits> {
        let mut result = ZERO;
        for (i, b) in self.take(bytes)?.iter().enumerate() {
            result.0[i / 8] |= (*b as u64) << (8 * (i % 8));
        }
        if result.highest().is_some_and(|i| i >= limit) {
            return Err("noncanonical SCWR bitset padding");
        }
        Ok(result)
    }
}

fn parse(data: &[u8]) -> Result<Request> {
    let mut r = Reader { data, at: 0 };
    if r.take(4)? != b"SCWR" {
        return Err("incorrect SCWR magic");
    }
    let request_sha256 = r.take(32)?.try_into().map_err(|_| "invalid digest length")?;
    let (n, gate_count, amp_count, prob_count) = (r.number()?, r.number()?, r.number()?, r.number()?);
    if !(1..=MAX_N).contains(&n) || gate_count > MAX_GATES
        || amp_count > MAX_QUERIES || prob_count > MAX_QUERIES
    {
        return Err("SCWR count limit");
    }
    let bytes = n.div_ceil(8);
    let basis = r.bits(bytes, n)?;
    let mut gates = Vec::with_capacity(gate_count);
    let mut hadamards = 0;
    for _ in 0..gate_count {
        let (op, a, b) = (r.byte()?, r.number()?, r.number()?);
        if a >= n || (op != 3 && b != 65535) {
            return Err("invalid gate operands");
        }
        let gate = match op {
            0 => { hadamards += 1; Gate::H(a) }
            1 => Gate::X(a),
            2 => Gate::Z(a),
            3 if b < n && b != a => Gate::Cx(a, b),
            _ => return Err("invalid SCWR gate"),
        };
        gates.push(gate);
    }
    if hadamards > MAX_H {
        return Err("SCWR Hadamard count limit");
    }
    let mut amplitudes = Vec::with_capacity(amp_count);
    for _ in 0..amp_count {
        let point = r.bits(bytes, n)?;
        if amplitudes.contains(&point) {
            return Err("duplicate SCWR amplitude");
        }
        amplitudes.push(point);
    }
    let mut probabilities = Vec::with_capacity(prob_count);
    for _ in 0..prob_count {
        let count = r.number()?;
        if count > n {
            return Err("SCWR marginal wire-count limit");
        }
        let mut mask = ZERO;
        let mut wires = Vec::with_capacity(count);
        for _ in 0..count {
            let wire = r.number()?;
            if wire >= n || mask.get(wire) {
                return Err("invalid SCWR marginal wire");
            }
            mask.set(wire);
            wires.push(wire);
        }
        let outcome = r.bits(bytes, count)?;
        let query = Query { wires, outcome };
        if probabilities.contains(&query) {
            return Err("duplicate SCWR marginal");
        }
        probabilities.push(query);
    }
    if r.at != data.len() {
        return Err("trailing SCWR bytes");
    }
    Ok(Request { request_sha256, n, basis, gates, amplitudes, probabilities })
}

struct Work(usize);

impl Work {
    fn take(&mut self, amount: usize) -> Result<()> {
        self.0 = self.0.checked_sub(amount).ok_or("native witness work limit")?;
        Ok(())
    }
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
struct Witness {
    member: bool,
    value: Bits,
}

struct Factor {
    pivots: Vec<Option<(Bits, Bits)>>,
    active: Vec<usize>,  // ascending highest-wire pivots, constructed lazily for duals
    dirty: bool,
    union: Bits,
    count: usize,
}

impl Factor {
    fn new(n: usize) -> Self {
        Self { pivots: vec![None; n], active: Vec::new(), dirty: false, union: ZERO, count: 0 }
    }

    fn reduce(&self, mut target: Bits, work: &mut Work) -> Result<(Bits, Bits)> {
        let mut coordinates = ZERO;
        while let Some(p) = target.highest() {
            work.take(1)?;
            let Some((row, combination)) = self.pivots[p] else { break };
            target.xor(row);
            coordinates.xor(combination);
        }
        Ok((target, coordinates))
    }

    fn insert(&mut self, column: Bits, work: &mut Work) -> Result<Option<Bits>> {
        work.take(1)?;
        let (value, mut coordinates) = self.reduce(column, work)?;
        let dependent = if let Some(pivot) = value.highest() {
            coordinates.set(self.count);
            self.pivots[pivot] = Some((value, coordinates));
            self.dirty = true;
            None
        } else {
            Some(coordinates)
        };
        self.count += 1;
        self.union.or(column);
        Ok(dependent)
    }

    fn build(columns: &[Bits], n: usize, work: &mut Work) -> Result<Self> {
        let mut factor = Self::new(n);
        for &column in columns {
            if factor.insert(column, work)?.is_some() {
                return Err("internal dependent affine columns");
            }
        }
        Ok(factor)
    }

    fn dual(&mut self, coordinate: Option<usize>, mut mask: Bits, work: &mut Work) -> Result<Bits> {
        if self.dirty {
            work.take(self.pivots.len())?;
            self.active = self.pivots.iter().enumerate().filter_map(|(i, p)| p.as_ref().map(|_| i))
                .collect();
            self.dirty = false;
        }
        work.take(self.active.len())?;
        for &pivot in &self.active {
            let (row, combination) = self.pivots[pivot].ok_or("internal missing pivot")?;
            if mask.dot(row) ^ coordinate.is_some_and(|i| combination.get(i)) {
                mask.flip(pivot);
            }
        }
        Ok(mask)
    }

    fn witness(&mut self, target: Bits, work: &mut Work) -> Result<Witness> {
        work.take(1)?;
        let (value, coordinates) = self.reduce(target, work)?;
        let Some(p) = value.highest() else { return Ok(Witness { member: true, value: coordinates }) };
        let mut free = Bits::one(p);
        if self.union.get(p) {
            free = self.dual(None, free, work)?;
        }
        Ok(Witness { member: false, value: free })
    }
}

struct State {
    offset: Bits,
    columns: Vec<Bits>,
    linear: Bits,
    rows: Vec<Bits>,
    global: bool,
    factor: Option<Factor>,
}

impl State {
    fn new(offset: Bits) -> Self {
        Self { offset, columns: Vec::new(), linear: ZERO, rows: Vec::new(), global: false, factor: None }
    }

    fn phase_delta(&self, coordinates: Bits, work: &mut Work) -> Result<bool> {
        let mut phase = self.linear.dot(coordinates);
        for i in coordinates.indices() {
            work.take(1)?;
            phase ^= self.rows[i].dot(coordinates);
        }
        Ok(phase)
    }

    fn span(&mut self, target: Bits, n: usize, work: &mut Work) -> Result<Witness> {
        if self.factor.is_none() {
            self.factor = Some(Factor::build(&self.columns, n, work)?);
        }
        self.factor.as_mut().ok_or("internal missing factor")?.witness(target, work)
    }

    fn apply(&mut self, gate: Gate, n: usize, work: &mut Work) -> Result<Option<Witness>> {
        work.take(1)?;
        let target = match gate {
            Gate::X(t) => { self.offset.flip(t); return Ok(None) }
            Gate::Cx(a, b) => {
                if self.offset.get(a) { self.offset.flip(b) }
                work.take(self.columns.len())?;
                let mut changed = false;
                for column in &mut self.columns {
                    if column.get(a) {
                        column.flip(b);
                        changed = true;
                    }
                }
                if changed { self.factor = None }
                return Ok(None);
            }
            Gate::H(t) | Gate::Z(t) => t,
        };
        let bias = self.offset.get(target);
        let mut linear = ZERO;
        work.take(self.columns.len())?;
        for (i, col) in self.columns.iter().enumerate() {
            if col.get(target) { linear.set(i) }
        }
        if matches!(gate, Gate::Z(_)) {
            self.global ^= bias;
            self.linear.xor(linear);
            return Ok(None);
        }
        let axis = Bits::one(target);
        let witness = if linear == ZERO {
            Witness { member: false, value: axis }
        } else {
            self.span(axis, n, work)?
        };

        if !witness.member {
            let rank = self.columns.len();
            if rank >= n { return Err("invalid native growth rank") }
            work.take(rank)?;
            if linear != ZERO {
                for column in &mut self.columns {
                    if column.get(target) { column.flip(target) }
                }
                self.factor = None;
            } else if let Some(factor) = &mut self.factor {
                if factor.insert(axis, work)?.is_some() {
                    return Err("internal dependent append");
                }
            }
            self.columns.push(axis);
            if bias {
                self.offset.flip(target);
                self.linear.flip(rank);
            }
            for i in linear.indices() {
                work.take(1)?;
                self.rows[i].flip(rank);
            }
            self.rows.push(ZERO);
            return Ok(Some(witness));
        }

        self.factor = None;
        let relation = witness.value;
        let drop = relation.low().ok_or("invalid native contraction witness")?;
        let alpha = self.phase_delta(relation, work)?;
        let mut polar = ZERO;
        work.take(self.rows.len() * 2)?;
        for (i, row) in self.rows.iter().enumerate() {
            if relation.get(i) { polar.xor(*row) }
            if row.dot(relation) { polar.flip(i) }
        }
        for (i, column) in self.columns.iter_mut().enumerate() {
            if column.get(target) != polar.get(i) { column.flip(target) }
        }
        self.columns.remove(drop);
        if bias != alpha { self.offset.flip(target) }
        let a = linear.omit(drop);
        let lam = polar.omit(drop);
        self.linear = self.linear.omit(drop);
        self.linear.xor(a.and(lam));
        if bias { self.linear.xor(lam) }
        if alpha { self.linear.xor(a) }
        self.global ^= bias & alpha;
        self.rows.remove(drop);
        work.take(self.rows.len())?;
        for (i, row) in self.rows.iter_mut().enumerate() {
            *row = row.omit(drop);
            let mut cross = ZERO;
            if a.get(i) { cross.xor(lam) }
            if lam.get(i) { cross.xor(a) }
            cross.keep_upper(i);
            row.xor(cross);
        }
        Ok(Some(witness))
    }
}

struct Writer {
    data: Vec<u8>,
    bytes: usize,
}

impl Writer {
    fn new(bytes: usize) -> Self {
        Self { data: Vec::new(), bytes }
    }

    fn extend(&mut self, value: &[u8]) -> Result<()> {
        if self.data.len() + value.len() > MAX_OUTPUT {
            return Err("native witness output limit");
        }
        self.data.extend_from_slice(value);
        Ok(())
    }

    fn byte(&mut self, value: u8) -> Result<()> { self.extend(&[value]) }
    fn number(&mut self, value: usize) -> Result<()> {
        self.extend(&u16::try_from(value).map_err(|_| "SCWS integer overflow")?.to_le_bytes())
    }

    fn bits(&mut self, mask: Bits) -> Result<()> {
        let mut bytes = [0_u8; WORDS * 8];
        for (i, word) in mask.0.into_iter().enumerate() {
            bytes[i * 8..i * 8 + 8].copy_from_slice(&word.to_le_bytes());
        }
        self.extend(&bytes[..self.bytes])
    }

    fn witness(&mut self, witness: Witness) -> Result<()> {
        self.byte(witness.member as u8)?;
        self.bits(witness.value)
    }
}

fn projection(columns: &[Bits], mask: Bits, n: usize, work: &mut Work, w: &mut Writer)
    -> Result<(Factor, usize)>
{
    let mut factor = Factor::new(n);
    let mut independent = Vec::new();
    let mut dependent = Vec::new();
    let mut occupied = ZERO;
    let mut short = true;
    work.take(columns.len())?;
    for (i, &original) in columns.iter().enumerate() {
        let column = original.and(mask);
        if let Some(coefficients) = factor.insert(column, work)? {
            dependent.push(coefficients);
        } else {
            independent.push(i);
            short &= occupied.and(column) == ZERO;
            occupied.or(column);
        }
    }
    let rank = independent.len();
    w.number(rank)?;
    let mut compact = vec![None; columns.len()];
    for (j, &i) in independent.iter().enumerate() {
        w.number(i)?;
        compact[i] = Some(j);
    }
    for &i in &independent {
        let dual = if short {
            Bits::one(columns[i].and(mask).low().ok_or("zero independent projected column")?)
        } else {
            factor.dual(Some(i), ZERO, work)?
        };
        w.bits(dual)?;
    }
    for original in dependent {
        let mut coefficients = ZERO;
        for j in original.indices() {
            work.take(1)?;
            coefficients.set(compact[j].ok_or("nonbasis index in projected combination")?);
        }
        w.bits(coefficients)?;
    }
    Ok((factor, rank))
}

fn produce(request: &Request) -> Result<Vec<u8>> {
    let mut work = Work(MAX_WORK);
    let mut state = State::new(request.basis);
    let mut hadamards = Vec::new();
    for &gate in &request.gates {
        if let Some(witness) = state.apply(gate, request.n, &mut work)? {
            hadamards.push(witness);
        }
    }

    let mut w = Writer::new(request.n.div_ceil(8));
    let rank = state.columns.len();
    w.extend(b"SCWS")?;
    w.extend(&request.request_sha256)?;
    w.number(rank)?;
    w.byte(state.global as u8)?;
    w.bits(state.offset)?;
    for &column in &state.columns { w.bits(column)? }
    w.bits(state.linear)?;
    for &row in &state.rows { w.bits(row)? }
    for witness in hadamards { w.witness(witness)? }
    for &address in &request.amplitudes {
        let mut target = address;
        target.xor(state.offset);
        let witness = state.span(target, request.n, &mut work)?;
        let (sign, exponent): (i8, usize) = if witness.member {
            (if state.global ^ state.phase_delta(witness.value, &mut work)? { -1 } else { 1 }, rank)
        } else {
            (0, 0)
        };
        w.witness(witness)?;
        w.byte(sign as u8)?;
        w.number(exponent)?;
    }

    let mut unique = Vec::new();
    let mut marginals = Vec::new();
    for query in &request.probabilities {
        work.take(1 + query.wires.len())?;
        let mut mask = ZERO;
        let mut target = ZERO;
        for (i, &wire) in query.wires.iter().enumerate() {
            mask.set(wire);
            if query.outcome.get(i) ^ state.offset.get(wire) { target.set(wire) }
        }
        let index = unique.iter().position(|old| *old == mask).unwrap_or_else(|| {
            unique.push(mask);
            unique.len() - 1
        });
        marginals.push((index, target));
    }
    w.number(unique.len())?;
    let mut projected = Vec::new();
    for mask in unique {
        projected.push(projection(&state.columns, mask, request.n, &mut work, &mut w)?);
    }
    for (index, target) in marginals {
        let (factor, rank) = &mut projected[index];
        let witness = factor.witness(target, &mut work)?;
        w.witness(witness)?;
        w.byte(witness.member as u8)?;
        w.number(if witness.member { *rank } else { 0 })?;
    }
    Ok(w.data)
}

fn run() -> std::result::Result<(), String> {
    if std::env::args_os().len() != 1 {
        return Err("unexpected argument".to_owned());
    }
    let mut input = Vec::new();
    io::stdin().lock().take((MAX_INPUT + 1) as u64).read_to_end(&mut input)
        .map_err(|error| error.to_string())?;
    if input.len() > MAX_INPUT {
        return Err("SCWR input byte limit".to_owned());
    }
    let request = parse(&input)?;
    let output = produce(&request)?;
    io::stdout().lock().write_all(&output).map_err(|error| error.to_string())?;
    Ok(())
}

fn main() {
    if let Err(error) = run() {
        eprintln!("clifford witness native: {error}");
        std::process::exit(2);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn bits_forget_crosses_words() {
        let mut bits = ZERO;
        for i in [0, 62, 63, 64, 65, 128, 999] { bits.set(i) }
        assert_eq!(bits.omit(63).indices().collect::<Vec<_>>(), vec![0,62,63,64,127,998]);
        assert_eq!(bits.omit(64).indices().collect::<Vec<_>>(), vec![0,62,63,64,127,998]);
    }

    #[test]
    fn contraction_and_global_sign() {
        let mut work = Work(MAX_WORK);
        let mut state = State::new(Bits::one(0));
        let first = state.apply(Gate::H(0), 1, &mut work).unwrap().unwrap();
        assert!(!first.member);
        assert_eq!(state.linear, Bits::one(0));
        assert_eq!(state.columns, vec![Bits::one(0)]);
        let second = state.apply(Gate::H(0), 1, &mut work).unwrap().unwrap();
        assert!(second.member);
        assert_eq!(state.offset, Bits::one(0));
        assert!(state.columns.is_empty());
        assert!(!state.global);
        state.apply(Gate::Z(0), 1, &mut work).unwrap();
        assert!(state.global);
    }

    #[test]
    fn general_projection_dual_and_separation() {
        let mut work = Work(MAX_WORK);
        let mut cols = [Bits::one(0), Bits::one(1), ZERO];
        cols[0].set(2);
        cols[1].set(2);
        cols[2] = cols[0];
        cols[2].xor(cols[1]);
        let mut full = ZERO;
        for i in 0..3 { full.set(i) }
        let mut writer = Writer::new(1);
        let (mut factor, rank) = projection(&cols, full, 3, &mut work, &mut writer).unwrap();
        assert_eq!(rank, 2);
        let separator = factor.witness(Bits::one(2), &mut work).unwrap();
        assert!(!separator.member);
        assert!(separator.value.get(2));
        assert!(cols.iter().all(|v| !v.dot(separator.value)));
        let member = factor.witness(cols[2], &mut work).unwrap();
        assert_eq!(member.value.indices().collect::<Vec<_>>(), vec![0, 1]);
    }

    #[test]
    fn request_framing_and_limits() {
        let mut req = b"SCWR".to_vec();
        req.extend([0xab; 32]);
        req.extend(b"\x01\x00\x00\x00\x00\x00\x00\x00\x00");
        let parsed = parse(&req).unwrap();
        assert_eq!(&produce(&parsed).unwrap()[4..36], &[0xab; 32]);
        req[44] = 2;
        assert!(parse(&req).is_err());
        req[44] = 0;
        req.push(0);
        assert!(parse(&req).is_err());
        assert!(parse(&req[..10]).is_err());
        let mut work = Work(0);
        assert!(State::new(ZERO).apply(Gate::H(0), 1, &mut work).is_err());
    }
}
