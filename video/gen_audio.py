"""
Synthesizes a warm, melancholic Night City lo-fi electric piano + soft analog pad
soundtrack with tasteful micro-foley cues (48 kHz, stereo, 16-bit PCM WAV, 34.50s).
"""
import math
import os
import wave
import numpy as np


def fft_lowpass(x: np.ndarray, cutoff_hz: float, sr: int, order: int = 4) -> np.ndarray:
    """Zero-phase smooth Butterworth-like frequency-domain low-pass filter using numpy rfft."""
    n = len(x)
    freqs = np.fft.rfftfreq(n, d=1.0 / sr)
    h = 1.0 / np.sqrt(1.0 + (freqs / cutoff_hz) ** (2 * order))
    return np.fft.irfft(np.fft.rfft(x) * h, n=n)


def fft_bandpass(x: np.ndarray, low_hz: float, high_hz: float, sr: int, order: int = 3) -> np.ndarray:
    """Zero-phase smooth frequency-domain band-pass filter using numpy rfft."""
    n = len(x)
    freqs = np.fft.rfftfreq(n, d=1.0 / sr)
    hp = 1.0 / np.sqrt(1.0 + (low_hz / np.maximum(freqs, 1e-6)) ** (2 * order))
    hp[0] = 0.0
    lp = 1.0 / np.sqrt(1.0 + (freqs / high_hz) ** (2 * order))
    return np.fft.irfft(np.fft.rfft(x) * hp * lp, n=n)

OUT_WAV = os.path.join(os.path.dirname(os.path.abspath(__file__)), "soundtrack.wav")
SR = 48000
DURATION = 34.50
N_SAMPLES = int(round(SR * DURATION))

# 92 BPM -> 1 beat = 60/92 s, 1 bar = 4 beats
BPM = 92.0
BEAT = 60.0 / BPM
BAR = 4.0 * BEAT  # 2.60869565s


def midi_to_hz(midi: float) -> float:
    return 440.0 * (2.0 ** ((midi - 69.0) / 12.0))


def add_stereo_note(buf_l, buf_r, start_t, freq, dur, amp, pan=0.0, warmth=1.0):
    i0 = int(start_t * SR)
    total_dur = dur + 1.4
    n = int(total_dur * SR)
    if i0 >= N_SAMPLES or i0 + n <= 0:
        return
    j0 = max(0, i0)
    j1 = min(N_SAMPLES, i0 + n)
    t = np.arange(j0 - i0, j1 - i0, dtype=np.float64) / SR

    # Soft attack + natural Rhodes electric piano decay
    atk = 1.0 - np.exp(-t / 0.012)
    rel_start = dur
    rel = np.where(t > rel_start, np.exp(-(t - rel_start) / 0.42), 1.0)
    env_fund = atk * np.exp(-t / (1.85 * warmth + 0.45)) * rel
    env_h2 = atk * np.exp(-t / 0.55) * rel
    env_h3 = atk * np.exp(-t / 0.16) * rel
    env_tine = atk * np.exp(-t / 0.055) * rel

    # Slight natural stereo chorusing & gentle vibrato
    vib = np.sin(2.0 * np.pi * 4.6 * t) * 0.0014
    ph_l = 2.0 * np.pi * freq * (1.0 - 0.0005 + vib) * t
    ph_r = 2.0 * np.pi * freq * (1.0 + 0.0005 + vib) * t

    sig_l = (
        np.sin(ph_l) * env_fund
        + 0.24 * np.sin(2.0 * ph_l + 0.2) * env_h2
        + 0.08 * np.sin(3.0 * ph_l) * env_h3
        + 0.045 * np.sin(5.0 * ph_l) * env_tine
    )
    sig_r = (
        np.sin(ph_r + 0.04) * env_fund
        + 0.24 * np.sin(2.0 * ph_r + 0.25) * env_h2
        + 0.08 * np.sin(3.0 * ph_r) * env_h3
        + 0.045 * np.sin(5.0 * ph_r) * env_tine
    )

    g_l = amp * math.cos((pan + 1.0) * math.pi * 0.25)
    g_r = amp * math.sin((pan + 1.0) * math.pi * 0.25)
    buf_l[j0:j1] += sig_l * g_l
    buf_r[j0:j1] += sig_r * g_r


def add_pad_chord(buf_l, buf_r, start_t, freqs, dur, amp):
    i0 = int(start_t * SR)
    n = int((dur + 1.8) * SR)
    j0 = max(0, i0)
    j1 = min(N_SAMPLES, i0 + n)
    if j0 >= j1:
        return
    t = np.arange(j0 - i0, j1 - i0, dtype=np.float64) / SR
    fade_in = np.minimum(1.0, t / 0.55)
    fade_out = np.where(t > dur - 0.35, np.exp(-(t - (dur - 0.35)) / 0.55), 1.0)
    env = 0.5 * (1.0 - np.cos(math.pi * fade_in)) * fade_out

    sl = np.zeros_like(t)
    sr = np.zeros_like(t)
    for k, f in enumerate(freqs):
        # Soft warm band-limited analog saw approximation (4 mellow harmonics)
        det = 0.0022 * ((k % 3) - 1)
        for m, w in [(1, 1.0), (2, 0.34), (3, 0.14), (4, 0.05)]:
            sl += (w / len(freqs)) * np.sin(2.0 * np.pi * f * (1.0 - det) * m * t + k * 0.7)
            sr += (w / len(freqs)) * np.sin(2.0 * np.pi * f * (1.0 + det) * m * t + k * 1.1)

    buf_l[j0:j1] += sl * env * amp
    buf_r[j0:j1] += sr * env * amp


def add_sub_bass(buf_l, buf_r, start_t, freq, dur, amp):
    i0 = int(start_t * SR)
    n = int((dur + 0.5) * SR)
    j0 = max(0, i0)
    j1 = min(N_SAMPLES, i0 + n)
    if j0 >= j1:
        return
    t = np.arange(j0 - i0, j1 - i0, dtype=np.float64) / SR
    atk = 1.0 - np.exp(-t / 0.045)
    rel = np.where(t > dur - 0.12, np.exp(-(t - (dur - 0.12)) / 0.25), 1.0)
    env = atk * np.exp(-t / 3.8) * rel
    wave_sig = (np.sin(2.0 * np.pi * freq * t) + 0.16 * np.sin(4.0 * np.pi * freq * t)) * env * amp
    buf_l[j0:j1] += wave_sig
    buf_r[j0:j1] += wave_sig


def add_whoosh(buf_l, buf_r, rng, start_t, dur, amp):
    i0 = int(start_t * SR)
    n = int(dur * SR)
    j0 = max(0, i0)
    j1 = min(N_SAMPLES, i0 + n)
    if j0 >= j1:
        return
    t = np.arange(j0 - i0, j1 - i0, dtype=np.float64) / SR
    noise_l = rng.standard_normal(j1 - j0)
    noise_r = rng.standard_normal(j1 - j0)
    nl = fft_bandpass(noise_l, 220.0, 1150.0, SR, order=3)
    nr = fft_bandpass(noise_r, 220.0, 1150.0, SR, order=3)
    env = np.sin(math.pi * (t / dur)) ** 1.6
    buf_l[j0:j1] += nl * env * amp
    buf_r[j0:j1] += nr * env * amp


def add_soft_tick(buf_l, buf_r, time_s, pitch_hz=580.0, amp=0.045, pan=0.0):
    i0 = int(time_s * SR)
    n = int(0.14 * SR)
    j0 = max(0, i0)
    j1 = min(N_SAMPLES, i0 + n)
    if j0 >= j1:
        return
    t = np.arange(j0 - i0, j1 - i0, dtype=np.float64) / SR
    env = (1.0 - np.exp(-t / 0.002)) * np.exp(-t / 0.028)
    sig = (np.sin(2.0 * np.pi * pitch_hz * t) + 0.35 * np.sin(2.0 * np.pi * pitch_hz * 1.5 * t)) * env * amp
    g_l = math.cos((pan + 1.0) * math.pi * 0.25)
    g_r = math.sin((pan + 1.0) * math.pi * 0.25)
    buf_l[j0:j1] += sig * g_l
    buf_r[j0:j1] += sig * g_r


def apply_stereo_reverb(l_in, r_in, wet=0.26):
    # Clean multi-tap stereo feedback-free early/late reflection network
    out_l = l_in.copy()
    out_r = r_in.copy()
    taps = [
        (0.029, 0.22, 0.12),
        (0.053, 0.14, 0.20),
        (0.089, 0.18, 0.10),
        (0.137, 0.09, 0.16),
        (0.211, 0.12, 0.08),
        (0.317, 0.07, 0.11),
        (0.461, 0.05, 0.06),
    ]
    wet_l = np.zeros_like(l_in)
    wet_r = np.zeros_like(r_in)
    for d_sec, g_same, g_cross in taps:
        d = int(d_sec * SR)
        if d >= N_SAMPLES:
            continue
        wet_l[d:] += l_in[:-d] * g_same + r_in[:-d] * g_cross
        wet_r[d:] += r_in[:-d] * g_same + l_in[:-d] * g_cross
    wet_l = fft_lowpass(wet_l, 2600.0, SR, order=2)
    wet_r = fft_lowpass(wet_r, 2600.0, SR, order=2)
    return out_l + wet * wet_l, out_r + wet * wet_r


def main():
    rng = np.random.default_rng(42)
    ep_l = np.zeros(N_SAMPLES, dtype=np.float64)
    ep_r = np.zeros(N_SAMPLES, dtype=np.float64)
    pad_l = np.zeros(N_SAMPLES, dtype=np.float64)
    pad_r = np.zeros(N_SAMPLES, dtype=np.float64)
    bass_l = np.zeros(N_SAMPLES, dtype=np.float64)
    bass_r = np.zeros(N_SAMPLES, dtype=np.float64)
    fx_l = np.zeros(N_SAMPLES, dtype=np.float64)
    fx_r = np.zeros(N_SAMPLES, dtype=np.float64)

    # Chord progression: Fm9 -> DbMaj7 -> AbMaj7 -> Eb6/9 (MIDI notes)
    chords = [
        {"bass": 29, "notes": [53, 60, 63, 67, 68]},  # Fm9
        {"bass": 37, "notes": [49, 56, 60, 61, 65]},  # DbMaj7
        {"bass": 32, "notes": [44, 51, 55, 56, 60]},  # AbMaj7
        {"bass": 39, "notes": [51, 58, 60, 63, 67]},  # Eb6/9
    ]

    # Sparse nostalgic top melody phrases (bar_offset_in_cycle, beat_offset, midi, dur_beats, pan)
    melody_phrases = [
        (0, 1.5, 79, 1.6, -0.25),
        (0, 3.0, 77, 1.4, -0.15),
        (1, 0.5, 75, 2.0, 0.20),
        (1, 3.0, 72, 1.5, 0.12),
        (2, 1.0, 75, 1.8, -0.20),
        (2, 2.5, 79, 1.4, 0.15),
        (2, 3.5, 80, 1.2, 0.25),
        (3, 0.5, 79, 2.2, 0.08),
        (3, 3.0, 75, 1.6, -0.12),
    ]

    num_bars = int(math.ceil(DURATION / BAR)) + 1
    for bar_idx in range(num_bars):
        bar_t = bar_idx * BAR
        if bar_t >= DURATION:
            break
        ch = chords[bar_idx % 4]

        # Warm electric piano rolled chord on downbeat
        for ni, m in enumerate(ch["notes"]):
            roll_t = bar_t + ni * 0.022
            pan = -0.32 + (ni / max(1, len(ch["notes"]) - 1)) * 0.64
            add_stereo_note(ep_l, ep_r, roll_t, midi_to_hz(m), BAR * 0.88, 0.11, pan=pan)

        # Gentle Rhodes echo comping on beat 2.5
        if bar_idx >= 1 and bar_t + 2.5 * BEAT < DURATION - 0.8:
            for ni, m in enumerate(ch["notes"][1:4]):
                add_stereo_note(
                    ep_l, ep_r,
                    bar_t + 2.5 * BEAT + ni * 0.018,
                    midi_to_hz(m),
                    BEAT * 1.3,
                    0.055,
                    pan=0.18 - ni * 0.14,
                    warmth=0.75,
                )

        # Warm pad underneath
        add_pad_chord(pad_l, pad_r, bar_t, [midi_to_hz(n) for n in ch["notes"][:4]], BAR, 0.085)

        # Sub bass on beat 1 (and gentle fifth/octave pickup on beat 3.5)
        add_sub_bass(bass_l, bass_r, bar_t, midi_to_hz(ch["bass"]), BAR * 0.85, 0.16)
        if bar_idx >= 2 and bar_t + 3.5 * BEAT < DURATION - 1.0:
            add_sub_bass(bass_l, bass_r, bar_t + 3.5 * BEAT, midi_to_hz(ch["bass"] + 12), BEAT * 0.45, 0.07)

    # Melodic bell/Rhodes phrases in bars 2..12
    for cycle in range(3):
        base_bar = 2 + cycle * 4
        for bo, beat_off, midi, d_beats, pan in melody_phrases:
            t_note = (base_bar + bo) * BAR + beat_off * BEAT
            if 2.0 <= t_note < DURATION - 1.8:
                add_stereo_note(ep_l, ep_r, t_note, midi_to_hz(midi), d_beats * BEAT, 0.075, pan=pan, warmth=1.25)

    # Low-pass filter analog pad gently at 900 Hz
    pad_l = fft_lowpass(pad_l, 900.0, SR, order=4)
    pad_r = fft_lowpass(pad_r, 900.0, SR, order=4)

    # Subtle Night City room air (ultra-soft distant rain warmth)
    air_l = rng.standard_normal(N_SAMPLES)
    air_r = rng.standard_normal(N_SAMPLES)
    air_l = fft_bandpass(air_l, 180.0, 1400.0, SR, order=2) * 0.0085
    air_r = fft_bandpass(air_r, 180.0, 1400.0, SR, order=2) * 0.0085

    # Subtle micro-foley cues aligned with video transitions
    add_whoosh(fx_l, fx_r, rng, 12.00, 0.70, 0.065)  # Shot 3 wipe start
    add_whoosh(fx_l, fx_r, rng, 14.15, 0.65, 0.048)  # Shot 3 wipe return
    for idx_step, ts in enumerate([18.30, 19.00, 19.70, 20.40, 21.70]):
        add_soft_tick(fx_l, fx_r, ts, pitch_hz=440 + idx_step * 55, amp=0.052, pan=-0.12 + idx_step * 0.06)
    # Soft Windows desktop glass chime at 25.05s
    add_stereo_note(fx_l, fx_r, 25.05, midi_to_hz(79), 0.75, 0.042, pan=-0.15, warmth=0.65)
    add_stereo_note(fx_l, fx_r, 25.13, midi_to_hz(84), 0.85, 0.038, pan=0.15, warmth=0.65)

    # Sum stems & apply warm stereo reverb
    dry_l = ep_l + pad_l + fx_l
    dry_r = ep_r + pad_r + fx_r
    rev_l, rev_r = apply_stereo_reverb(dry_l, dry_r, wet=0.28)
    mix_l = rev_l + bass_l + air_l
    mix_r = rev_r + bass_r + air_r

    # Smooth fade-in (0.4s) & fade-out (1.4s)
    t_all = np.arange(N_SAMPLES, dtype=np.float64) / SR
    fade_in = np.minimum(1.0, t_all / 0.40)
    fade_out = np.minimum(1.0, np.maximum(0.0, (DURATION - t_all) / 1.40))
    env_master = (0.5 - 0.5 * np.cos(math.pi * fade_in)) * (0.5 - 0.5 * np.cos(math.pi * fade_out))
    mix_l *= env_master
    mix_r *= env_master

    # RMS normalize to -16.5 dBFS & gentle tanh limiting
    rms = math.sqrt(float(np.mean(0.5 * (mix_l ** 2 + mix_r ** 2))))
    target_rms = 10.0 ** (-16.5 / 20.0)
    gain = target_rms / max(1e-8, rms)
    mix_l = np.tanh(mix_l * gain * 0.85) / 0.85
    mix_r = np.tanh(mix_r * gain * 0.85) / 0.85

    peak = max(float(np.max(np.abs(mix_l))), float(np.max(np.abs(mix_r))))
    if peak > 0.84:
        scale = 0.84 / peak
        mix_l *= scale
        mix_r *= scale

    final_rms_db = 20.0 * math.log10(math.sqrt(float(np.mean(0.5 * (mix_l ** 2 + mix_r ** 2)))) + 1e-12)
    final_peak_db = 20.0 * math.log10(max(float(np.max(np.abs(mix_l))), float(np.max(np.abs(mix_r)))) + 1e-12)

    stereo = np.stack([mix_l, mix_r], axis=1)
    pcm = np.clip(np.round(stereo * 32767.0), -32768, 32767).astype(np.int16)

    os.makedirs(os.path.dirname(OUT_WAV), exist_ok=True)
    with wave.open(OUT_WAV, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm.tobytes())

    print(
        f"Generated {OUT_WAV}: {N_SAMPLES / SR:.2f}s | {SR} Hz stereo | "
        f"RMS={final_rms_db:.2f} dBFS | Peak={final_peak_db:.2f} dBFS | NaNs={np.isnan(stereo).any()}"
    )


if __name__ == "__main__":
    main()
