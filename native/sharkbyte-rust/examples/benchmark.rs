// SPDX-License-Identifier: Apache-2.0
#![forbid(unsafe_code)]

// Research-only timer. This is not a flag or capability of the production worker.
use sharkbyte_quantum_worker::{simulate, MAX_REQUEST};
use std::hint::black_box;
use std::io::{self, Read};
use std::time::Instant;

fn run() -> Result<(), Box<dyn std::error::Error>> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    if args == ["--noop"] {
        return Ok(());
    }
    if args.len() != 2 {
        return Err("expected sample count and repetitions per sample".into());
    }
    let samples = args[0].parse::<usize>()?;
    let repetitions = args[1].parse::<usize>()?;
    if !(1..=1_000).contains(&samples) || !(1..=10_000).contains(&repetitions) {
        return Err("sample or repetition limit exceeded".into());
    }
    let mut request = Vec::new();
    io::stdin()
        .lock()
        .take((MAX_REQUEST + 1) as u64)
        .read_to_end(&mut request)?;
    for _ in 0..repetitions {
        black_box(simulate(black_box(&request))?);
    }
    let mut timings = Vec::with_capacity(samples);
    for _ in 0..samples {
        let started = Instant::now();
        for _ in 0..repetitions {
            black_box(simulate(black_box(&request))?);
        }
        timings.push(started.elapsed().as_nanos());
    }
    for sample in timings {
        println!("{sample}");
    }
    Ok(())
}

fn main() {
    if let Err(error) = run() {
        eprintln!("Rust benchmark: {error}");
        std::process::exit(1);
    }
}
