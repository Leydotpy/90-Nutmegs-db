# Dependency map

Every dependency must be human APPROVED. Waves are topological eligibility, not permission to parallelise. DJ-06 and DJ-22 are gates; DJ-24 requires actual providers/services.

- Wave 0: DJ-00
- Wave 1: DJ-01
- Wave 2: DJ-02
- Wave 3: DJ-03
- Wave 4: DJ-04, DJ-06A
- Wave 5: DJ-05, DJ-06B
- Wave 6: DJ-06C, DJ-06D
- Wave 7: DJ-06E
- Wave 8: DJ-06F
- Wave 9: DJ-06G
- Wave 10: DJ-06H
- Wave 11: DJ-06
- Wave 12: DJ-07
- Wave 13: DJ-08, DJ-09
- Wave 14: DJ-10, DJ-11
- Wave 15: DJ-12
- Wave 16: DJ-13, DJ-14, DJ-16, DJ-17, DJ-21
- Wave 17: DJ-15, DJ-19, DJ-22B
- Wave 18: DJ-18, DJ-20, DJ-22A, DJ-22E
- Wave 19: DJ-22C, DJ-22D
- Wave 20: DJ-22F
- Wave 21: DJ-22
- Wave 22: DJ-23, DJ-25
- Wave 23: DJ-24
- Wave 24: DJ-26

```mermaid
flowchart TD
  DJ00[DJ-00]
  DJ01[DJ-01]
  DJ02[DJ-02]
  DJ03[DJ-03]
  DJ04[DJ-04]
  DJ05[DJ-05]
  DJ06A[DJ-06A]
  DJ06B[DJ-06B]
  DJ06C[DJ-06C]
  DJ06D[DJ-06D]
  DJ06E[DJ-06E]
  DJ06F[DJ-06F]
  DJ06G[DJ-06G]
  DJ06H[DJ-06H]
  DJ06[DJ-06]
  DJ07[DJ-07]
  DJ08[DJ-08]
  DJ09[DJ-09]
  DJ10[DJ-10]
  DJ11[DJ-11]
  DJ12[DJ-12]
  DJ13[DJ-13]
  DJ14[DJ-14]
  DJ15[DJ-15]
  DJ16[DJ-16]
  DJ17[DJ-17]
  DJ18[DJ-18]
  DJ19[DJ-19]
  DJ20[DJ-20]
  DJ21[DJ-21]
  DJ22A[DJ-22A]
  DJ22B[DJ-22B]
  DJ22C[DJ-22C]
  DJ22D[DJ-22D]
  DJ22E[DJ-22E]
  DJ22F[DJ-22F]
  DJ22[DJ-22]
  DJ23[DJ-23]
  DJ24[DJ-24]
  DJ25[DJ-25]
  DJ26[DJ-26]
  DJ00 --> DJ01
  DJ01 --> DJ02
  DJ02 --> DJ03
  DJ01 --> DJ04
  DJ02 --> DJ04
  DJ03 --> DJ04
  DJ04 --> DJ05
  DJ02 --> DJ06A
  DJ03 --> DJ06A
  DJ06A --> DJ06B
  DJ06B --> DJ06C
  DJ06B --> DJ06D
  DJ04 --> DJ06D
  DJ06B --> DJ06E
  DJ06D --> DJ06E
  DJ06C --> DJ06F
  DJ06D --> DJ06F
  DJ06E --> DJ06F
  DJ06E --> DJ06G
  DJ06F --> DJ06G
  DJ06A --> DJ06H
  DJ06C --> DJ06H
  DJ06E --> DJ06H
  DJ06G --> DJ06H
  DJ05 --> DJ06H
  DJ06A --> DJ06
  DJ06B --> DJ06
  DJ06C --> DJ06
  DJ06D --> DJ06
  DJ06E --> DJ06
  DJ06F --> DJ06
  DJ06G --> DJ06
  DJ06H --> DJ06
  DJ06 --> DJ07
  DJ07 --> DJ08
  DJ04 --> DJ09
  DJ06 --> DJ09
  DJ07 --> DJ09
  DJ05 --> DJ10
  DJ09 --> DJ10
  DJ06 --> DJ11
  DJ07 --> DJ11
  DJ08 --> DJ11
  DJ09 --> DJ11
  DJ06 --> DJ12
  DJ07 --> DJ12
  DJ11 --> DJ12
  DJ05 --> DJ13
  DJ12 --> DJ13
  DJ06 --> DJ14
  DJ07 --> DJ14
  DJ12 --> DJ14
  DJ14 --> DJ15
  DJ10 --> DJ16
  DJ12 --> DJ16
  DJ05 --> DJ17
  DJ06 --> DJ17
  DJ07 --> DJ17
  DJ08 --> DJ17
  DJ12 --> DJ17
  DJ04 --> DJ18
  DJ05 --> DJ18
  DJ08 --> DJ18
  DJ12 --> DJ18
  DJ15 --> DJ18
  DJ16 --> DJ18
  DJ05 --> DJ19
  DJ07 --> DJ19
  DJ12 --> DJ19
  DJ14 --> DJ19
  DJ07 --> DJ20
  DJ09 --> DJ20
  DJ12 --> DJ20
  DJ15 --> DJ20
  DJ04 --> DJ21
  DJ05 --> DJ21
  DJ07 --> DJ21
  DJ09 --> DJ21
  DJ10 --> DJ21
  DJ11 --> DJ21
  DJ12 --> DJ21
  DJ14 --> DJ22A
  DJ15 --> DJ22A
  DJ09 --> DJ22A
  DJ12 --> DJ22A
  DJ10 --> DJ22B
  DJ12 --> DJ22B
  DJ16 --> DJ22B
  DJ08 --> DJ22C
  DJ16 --> DJ22C
  DJ18 --> DJ22C
  DJ15 --> DJ22D
  DJ18 --> DJ22D
  DJ19 --> DJ22D
  DJ11 --> DJ22E
  DJ12 --> DJ22E
  DJ19 --> DJ22E
  DJ16 --> DJ22F
  DJ17 --> DJ22F
  DJ21 --> DJ22F
  DJ22C --> DJ22F
  DJ22A --> DJ22
  DJ22B --> DJ22
  DJ22C --> DJ22
  DJ22D --> DJ22
  DJ22E --> DJ22
  DJ22F --> DJ22
  DJ20 --> DJ22
  DJ22 --> DJ23
  DJ13 --> DJ23
  DJ19 --> DJ23
  DJ22 --> DJ24
  DJ23 --> DJ24
  DJ22 --> DJ25
  DJ03 --> DJ25
  DJ05 --> DJ25
  DJ23 --> DJ26
  DJ24 --> DJ26
  DJ25 --> DJ26
```
