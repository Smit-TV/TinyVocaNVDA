//! `vocaru_analyze(text, ids, stress, capacity) -> count`
//!
//! Writes the token ids and stress marks (0 none, 1 primary, 2 secondary) of one Russian sentence.
//! Returns how many were written, or a negative number: -1 bad input, -2 the frontend refused the
//! text (nothing to pronounce), -3 more than `capacity` tokens (call again with a bigger buffer),
//! -4 the frontend panicked (caught, so the screen reader keeps running).

use std::ffi::{c_char, CStr};
use std::panic;

#[no_mangle]
pub unsafe extern "C" fn vocaru_analyze(text: *const c_char, ids: *mut i64, stress: *mut i64, capacity: usize) -> isize {
    if text.is_null() || ids.is_null() || stress.is_null() {
        return -1;
    }
    let text = match CStr::from_ptr(text).to_str() {
        Ok(text) => text.to_owned(),
        Err(_) => return -1,
    };
    let result = panic::catch_unwind(move || voca_ru_text::analyze(&text).map(|a| (a.tokens, a.stress)));
    let (tokens, marks) = match result {
        Ok(Ok(pair)) => pair,
        Ok(Err(_)) => return -2,
        Err(_) => return -4,
    };
    if tokens.len() > capacity || marks.len() != tokens.len() {
        return if tokens.len() > capacity { -3 } else { -4 };
    }
    for (i, (token, mark)) in tokens.iter().zip(marks.iter()).enumerate() {
        *ids.add(i) = *token as i64;
        *stress.add(i) = *mark as i64;
    }
    tokens.len() as isize
}

/// Silence the default panic message on stderr; the caller gets -4 instead.
#[no_mangle]
pub extern "C" fn vocaru_init() {
    panic::set_hook(Box::new(|_| {}));
}
