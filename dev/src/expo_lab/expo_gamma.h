/* Sony's numbers for the gammas of the picture profiles (settings 0x01070299 ... 0x010719f0), from the switch at libObj +0x496832 that
 * turns the stored number into VALUEID_PP_GAMMA_*. The factory settings of PP1 to PP10 agree with it. The ones not listed (ITU709 3,
 * Movie 4, Still 5, Cine1 6, Cine3 8, Cine4 9, ITU709 800 % 10) are read like a normal picture.
 * TV system (0x010704fd): 1 = NTSC, 0 = PAL, from the "Running on NTSC / PAL" message (viewUnified2 +0x283910). */
#ifndef EXPO_GAMMA_H
#define EXPO_GAMMA_H
#define G_CINE2  7u
#define G_SLOG2  11u
#define G_SLOG3  12u
#define G_HLG1   13u
#define G_HLG2   14u
#define G_HLG3   15u
#define G_HLG    16u
#define TV_PAL   0u
#endif
