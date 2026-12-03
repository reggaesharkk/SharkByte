//! AFP1 isolated bounded GF(2) factor/solve and quadratic-sign research example.
#![forbid(unsafe_code)]
use std::{
    hint::black_box,
    io::{self, Read, Write},
    time::Instant,
};

const N_MAX: usize = 1000;
const Q_MAX: usize = 256;
const MAX_REQUEST: usize = 11 + (N_MAX * 2 + Q_MAX + 2) * 128;
const WORK: usize = 32_000_000;
type Bits = Vec<u64>;
type Pivot = Option<(Bits, Bits)>;

struct Input {
    n: usize,
    rank: usize,
    offset: Bits,
    columns: Vec<Bits>,
    linear: Bits,
    rows: Vec<Bits>,
    global: bool,
    queries: Vec<Bits>,
}

#[derive(Debug, PartialEq)]
struct Witness {
    sign: i8,
    coordinates: Bits,
}

struct Budget(usize);
impl Budget {
    fn take(&mut self, words: usize) -> Result<(), &'static str> {
        self.0 = self.0.checked_sub(words).ok_or("kernel work limit")?;
        Ok(())
    }
}

fn bit_size(n: usize) -> usize {
    n.div_ceil(64)
}

fn bit(bits: &[u64], i: usize) -> bool {
    bits[i / 64] & (1 << (i % 64)) != 0
}

fn read_bits(bytes: &[u8], cursor: &mut usize, bits: usize) -> Result<Bits, &'static str> {
    let width = bit_size(bits) * 8;
    let view = bytes.get(*cursor..*cursor + width).ok_or("truncated vector")?;
    *cursor += width;
    let words: Bits = view
        .chunks_exact(8)
        .map(|item| u64::from_le_bytes(item.try_into().unwrap()))
        .collect();
    if bits % 64 != 0 && words[words.len() - 1] >> (bits % 64) != 0 {
        return Err("noncanonical vector padding");
    }
    Ok(words)
}

fn read_input(bytes: &[u8]) -> Result<Input, &'static str> {
    if bytes.len() < 11 || &bytes[..4] != b"AFP1" {
        return Err("invalid AFP1 header");
    }
    let n = u16::from_le_bytes([bytes[4], bytes[5]]) as usize;
    let rank = u16::from_le_bytes([bytes[6], bytes[7]]) as usize;
    let count = u16::from_le_bytes([bytes[8], bytes[9]]) as usize;
    if !(1..=N_MAX).contains(&n) || rank > n || !(1..=Q_MAX).contains(&count) || bytes[10] > 1 {
        return Err("invalid AFP1 dimensions or global bit");
    }
    let expected = 11 + (1 + rank + count) * bit_size(n) * 8 + (1 + rank) * bit_size(rank) * 8;
    if bytes.len() != expected {
        return Err("noncanonical AFP1 size");
    }
    let mut cursor = 11;
    let offset = read_bits(bytes, &mut cursor, n)?;
    let columns = (0..rank)
        .map(|_| read_bits(bytes, &mut cursor, n))
        .collect::<Result<Vec<_>, _>>()?;
    let linear = read_bits(bytes, &mut cursor, rank)?;
    let mut rows = Vec::with_capacity(rank);
    for i in 0..rank {
        let row = read_bits(bytes, &mut cursor, rank)?;
        let last = i / 64;
        let mask = u64::MAX >> (63 - i % 64);
        if row[..last].iter().any(|&word| word != 0) || row[last] & mask != 0 {
            return Err("phase row is not strictly upper triangular");
        }
        rows.push(row);
    }
    let queries = (0..count)
        .map(|_| read_bits(bytes, &mut cursor, n))
        .collect::<Result<Vec<_>, _>>()?;
    Ok(Input {
        n, rank, offset, columns, linear, rows, global: bytes[10] == 1, queries,
    })
}

fn highest(bits: &[u64]) -> Option<usize> {
    bits.iter().enumerate().rev().find_map(|(i, word)| {
        (*word != 0).then(|| i * 64 + 63 - word.leading_zeros() as usize)
    })
}

fn xor_assign(lhs: &mut [u64], rhs: &[u64]) {
    for (left, right) in lhs.iter_mut().zip(rhs) {
        *left ^= *right;
    }
}

fn dot(a: &[u64], b: &[u64]) -> bool {
    a.iter().zip(b).fold(0, |acc, (x, y)| acc ^ (x & y)).count_ones() & 1 != 0
}

fn factor(input: &Input, work: &mut Budget) -> Result<Vec<Pivot>, &'static str> {
    let mut pivots: Vec<Pivot> = vec![None; input.n];
    for (i, column) in input.columns.iter().enumerate() {
        let mut value = column.clone();
        let mut coordinate = vec![0; bit_size(input.rank)];
        coordinate[i / 64] = 1 << (i % 64);
        loop {
            work.take(value.len() + coordinate.len())?;
            let wire = highest(&value).ok_or("dependent affine columns")?;
            if let Some((known, combination)) = &pivots[wire] {
                xor_assign(&mut value, known);
                xor_assign(&mut coordinate, combination);
            } else {
                pivots[wire] = Some((value, coordinate));
                break;
            }
        }
    }
    Ok(pivots)
}

fn evaluate(input: &Input, pivots: &[Pivot], work: &mut Budget) -> Result<Vec<Witness>, &'static str> {
    let mut result = Vec::with_capacity(input.queries.len());
    for point in &input.queries {
        let mut coordinates = vec![0; bit_size(input.rank)];
        let mut target = point.clone();
        xor_assign(&mut target, &input.offset);
        loop {
            work.take(target.len() + coordinates.len())?;
            match highest(&target) {
                Some(wire) => {
                    if let Some((known, combination)) = &pivots[wire] {
                        xor_assign(&mut target, known);
                        xor_assign(&mut coordinates, combination);
                    } else {
                        coordinates.fill(0);
                        result.push(Witness { sign: 0, coordinates });
                        break;
                    }
                }
                None => {
                    let mut sign_bit = input.global ^ dot(&input.linear, &coordinates);
                    work.take(input.rank)?;
                    for (i, row) in input.rows.iter().enumerate() {
                        if bit(&coordinates, i) {
                            work.take(row.len())?;
                            sign_bit ^= dot(row, &coordinates);
                        }
                    }
                    result.push(Witness { sign: if sign_bit { -1 } else { 1 }, coordinates });
                    break;
                }
            }
        }
    }
    Ok(result)
}

fn run() -> Result<(), String> {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let repeats = match args.as_slice() {
        [] => 0,
        [mode, count] if mode == "--time" => count.parse::<usize>().ok()
            .filter(|x| (1..=31).contains(x)).ok_or("invalid --time count")?,
        _ => return Err(String::from("usage: affine_packed_kernel [--time COUNT]")),
    };
    let mut read = Vec::new();
    io::stdin().lock().take((MAX_REQUEST + 1) as u64).read_to_end(&mut read)
        .map_err(|err| err.to_string())?;
    if read.len() > MAX_REQUEST {
        return Err(String::from("AFP1 input past size limit"));
    }
    let input = read_input(&read)?;
    let mut output = io::stdout().lock();
    if repeats > 0 {
        let mut work = Budget(WORK);
        let warm = factor(&input, &mut work)?;
        black_box(evaluate(&input, &warm, &mut work)?);
        for _ in 0..repeats {
            work = Budget(WORK);
            let start = Instant::now();
            let pivots = factor(black_box(&input), &mut work)?;
            let factor_ns = start.elapsed().as_nanos();
            let start = Instant::now();
            black_box(evaluate(black_box(&input), black_box(&pivots), &mut work)?);
            let query_ns = start.elapsed().as_nanos();
            writeln!(output, "{factor_ns},{query_ns}").map_err(|err| err.to_string())?;
        }
    } else {
        let mut work = Budget(WORK);
        let pivots = factor(&input, &mut work)?;
        let witnesses = evaluate(&input, &pivots, &mut work)?;
        output.write_all(b"AFP1").map_err(|err| err.to_string())?;
        output.write_all(&(witnesses.len() as u16).to_le_bytes()).map_err(|err| err.to_string())?;
        for w in witnesses {
            let rank = if w.sign == 0 { 0 } else { input.rank as u16 };
            output.write_all(&w.sign.to_le_bytes()).map_err(|err| err.to_string())?;
            output.write_all(&rank.to_le_bytes()).map_err(|err| err.to_string())?;
            for word in w.coordinates {
                output.write_all(&word.to_le_bytes()).map_err(|err| err.to_string())?;
            }
        }
    }
    output.flush().map_err(|err| err.to_string())?;
    Ok(())
}

fn main() {
    if let Err(error) = run() {
        eprintln!("AFP1: {error}");
        std::process::exit(2);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn test_input() -> Input {
        Input {
            n: 65, rank: 2, offset: vec![4, 0], columns: vec![vec![2, 1], vec![1, 0]],
            linear: vec![1], rows: vec![vec![2], vec![0]], global: false,
            queries: vec![vec![4, 0], vec![6, 1], vec![7, 1], vec![5, 1]],
        }
    }

    #[test]
    fn signs_masks_and_nonsupport() {
        let input = test_input();
        let mut work = Budget(WORK);
        let pivots = factor(&input, &mut work).unwrap();
        let actual = evaluate(&input, &pivots, &mut work).unwrap();
        let expected = [(1, 0), (-1, 1), (1, 3), (0, 0)];
        for (w, (sign, index)) in actual.iter().zip(expected) {
            assert_eq!(w.sign, sign);
            assert_eq!(w.coordinates, vec![index]);
        }
    }

    #[test]
    fn dependent_basis_and_budget_refuse() {
        let mut input = test_input();
        input.columns[1] = input.columns[0].clone();
        assert_eq!(factor(&input, &mut Budget(WORK)).unwrap_err(), "dependent affine columns");
        assert_eq!(factor(&input, &mut Budget(0)).unwrap_err(), "kernel work limit");
    }

    #[test]
    fn parser_requires_exact_canonical_padding() {
        let mut bytes = b"AFP1\x01\x00\x00\x00\x01\x00\x00".to_vec();
        bytes.extend_from_slice(&[0; 16]);
        assert!(read_input(&bytes).is_ok());
        bytes[11] = 2;
        assert_eq!(read_input(&bytes).err(), Some("noncanonical vector padding"));
        assert!(read_input(&bytes[..bytes.len() - 1]).is_err());
        bytes.push(0);
        assert!(read_input(&bytes).is_err());
    }
}
