# Text check

Made by `python verify_text.py --report`. Lines are written as page:line.

## Confirmed

- 8,924 of 8,932 lines have exactly the letters, dots and marks in the text.
- All 6,236 ayah numbers were read digit by digit and are right. Each one comes straight after its ayah, except where noted below.
- 23,546 of 23,638 pairs of fathas and kasras that could have been on each other's lines are settled by the letters around them.
- 8,156 of 8,820 lines of text start and end where they do in the published edition. For the rest, the words on a line are worked out from what is drawn on it.

To test the check, 24,160 shapes were moved to a neighbouring line and 19,242 pairs of marks were swapped, leaving out the unsettled pairs below. 0 of the moves and 0 of the swaps went unnoticed.

## Not confirmed by the program

Everything in this section needs a person. `output/review.svg` shows the first two lists.

### Lines that don't match the text exactly

| Line | Drawn compared with the text | Reason |
|---|---|---|
| 189:15 | 1 extra (letters) | وَأَنفُسِهِمۡ is drawn in two pieces |
| 203:7 | 1 extra (letters) | صَٰلِحٗا is drawn in two pieces |
| 219:6 | 1 extra (letters) | نُنَجِّيكَ is drawn in two pieces |
| 282:14 | 1 extra (madda), 1 extra (small waw) | لِيَسُـۥٓـُٔواْ has a small waw and madda that this copy of the text leaves out |
| 324:4 | 1 missing (hamza) | The hamza of أَيۡدِيهِمۡ is joined to its alef |
| 341:7 | 1 missing (hamza) | The hamza of أَيۡدِيهِمۡ is joined to its alef |
| 387:3 | 1 extra (letters) | The lam alef in يَقۡتَتِلَانِ is drawn in two pieces |
| 480:13 | 1 extra (sajda bar) | The bar over the words of sajda is drawn in two pieces |

Where a group of letters is drawn in two pieces, the places of the fathas, kasras and ayah numbers along that line can't be checked either.

### Fathas and kasras close together (92 pairs)

A kasra on the first line sits next to a fatha on the line below it. They are the same shape, so if they were swapped both lines would still have the right number of marks. The number of pairs is in brackets when there is more than one.

19:11, 36:9, 37:13, 42:6, 43:3, 47:3, 48:9, 60:8, 61:13, 62:14 (2), 69:3, 70:3, 74:2 (2), 85:7, 94:2, 94:5, 127:11, 130:4, 131:12, 138:14, 144:1, 155:1, 162:7, 170:13, 188:8, 199:10, 203:9, 212:12, 215:13, 236:3, 236:7 (2), 237:11, 254:4 (2), 257:6, 257:7, 272:4 (2), 272:6, 274:11, 276:6, 286:13, 290:5, 291:3, 297:4, 313:12, 314:10, 316:8, 318:7, 319:9, 324:7, 326:7, 350:5, 358:4, 374:14, 380:8, 403:13, 406:5, 417:5, 421:2, 421:7, 425:4, 428:7, 431:2, 431:14, 437:12, 442:9, 446:6, 460:3, 460:6, 460:9, 469:12, 478:7, 484:13, 488:14, 493:6, 499:6, 504:3, 507:11 (2), 521:12, 547:4, 549:3, 553:8, 554:11, 579:7, 583:14, 597:14 (2)

### Surah titles (112)

The titles are decorative and aren't in the text, so their letters and marks were not checked. The lines around them have exactly what they should, so no mark has moved between a title and the text.

50:1 Aal 'Imran, 77:1 An-Nisa, 106:6 Al-Ma'ida, 128:1 Al-An'am, 151:1 Al-A'raf, 177:1 Al-Anfal, 187:1 At-Tawba, 208:1 Yunus, 221:7 Hud, 235:9 Yusuf, 249:1 Ar-Ra'd, 255:3 Ibrahim, 262:1 Al-Hijr, 267:7 An-Nahl, 282:1 Al-Israa, 293:10 Al-Kahf, 305:1 Maryam, 312:5 Ta-Ha, 322:1 Al-Anbiya, 332:1 Al-Hajj, 342:1 Al-Mu'minun, 350:1 An-Nur, 359:11 Al-Furqan, 367:1 Ash-Shu'ara, 377:1 An-Naml, 385:8 Al-Qasas, 396:8 Al-'Ankabut, 404:10 Ar-Rum, 411:1 Luqman, 415:1 As-Sajda, 418:1 Al-Ahzab, 428:1 Saba, 434:8 Fatir, 440:4 Ya-Sin, 446:1 As-Saffat, 453:1 Saad, 458:4 Az-Zumar, 467:3 Al-Ghafir, 477:1 Fussilat, 483:1 Ash-Shura, 489:5 Az-Zukhruf, 496:1 Ad-Dukhan, 499:1 Al-Jathiya, 502:7 Al-Ahqaf, 507:1 Muhammad, 511:1 Al-Fath, 515:7 Al-Hujurat, 518:1 Qaf, 520:12 Adh-Dhariyat, 523:8 At-Tur, 526:1 An-Najm, 528:10 Al-Qamar, 531:5 Ar-Rahman, 534:7 Al-Waqi'a, 537:11 Al-Hadid, 542:1 Al-Mujadila, 545:7 Al-Hashr, 549:1 Al-Mumtahana, 551:7 As-Saf, 553:1 Al-Jumu'a, 554:7 Al-Munafiqun, 556:1 At-Taghabun, 558:1 At-Talaq, 560:1 At-Tahrim, 562:1 Al-Mulk, 564:6 Al-Qalam, 566:10 Al-Haqqa, 568:9 Al-Ma'arij, 570:5 Nuh, 572:1 Al-Jinn, 574:1 Al-Muzzamil, 575:8 Al-Mudathir, 577:6 Al-Qiyama, 578:10 Al-Insan, 580:7 Al-Mursalat, 582:1 An-Naba, 583:8 An-Nazi'at, 585:1 Abasa, 586:2 At-Takwir, 587:1 Al-Infitar, 587:12 Al-Mutafifin, 589:3 Al-Inshiqaq, 590:2 Al-Buruj, 591:1 At-Tariq, 591:10 Al-A'la, 592:5 Al-Ghashiya, 593:3 Al-Fajr, 594:6 Al-Balad, 595:2 Ash-Shams, 595:11 Al-Layl, 596:6 Ad-Dhuhaa, 596:13 Ash-Sharh, 597:3 At-Tin, 597:9 Al-'Alaq, 598:4 Al-Qadr, 598:9 Al-Bayyina, 599:6 Az-Zalzala, 599:12 Al-'Adiyat, 600:4 Al-Qari'a, 600:11 At-Takathur, 601:1 Al-'Asr, 601:5 Al-Humaza, 601:11 Al-Fil, 602:1 Quraysh, 602:6 Al-Ma'un, 602:12 Al-Kawthar, 603:1 Al-Kafirun, 603:6 An-Nasr, 603:11 Al-Masad, 604:1 Al-Ikhlas, 604:5 Al-Falaq, 604:10 An-Nas

### Pieces that aren't part of the count

- 43 arms of a lam alef drawn as a separate piece: 101:7, 119:11, 131:15, 133:7, 138:4, 178:13, 181:3, 200:6, 234:1, 235:3, 241:7, 243:15, 252:5, 259:10, 275:6, 287:8, 288:14, 289:8, 320:5, 324:9, 326:4, 327:15, 328:11, 360:6, 360:11, 360:12, 362:6, 362:11, 393:2, 401:3, 413:7, 415:13, 417:4, 423:2, 424:8, 426:13, 493:6, 532:7, 536:14, 546:11, 561:7, 563:13, 574:5
- 46 specks too small to see, left over from the original files: 1:2, 1:6, 2:4 (3), 2:5 (2), 2:6 (2), 74:3, 77:9, 90:1, 91:14, 152:4, 216:15, 231:10, 233:6, 236:3, 238:14, 245:7, 248:11, 262:6, 263:7, 301:1, 303:9, 311:13, 346:2, 346:5, 348:7, 350:6, 350:11, 369:6, 370:8, 399:11, 424:11, 437:4, 441:4, 442:12, 453:15, 456:11, 487:7, 519:8, 523:1, 529:15, 536:6, 590:10

## What this can't show

- **Which letter is which.** Joined groups of letters are counted, not read. A wrong letter in the original drawing would not be noticed.
- **Fatha or kasra.** Both are the same stroke, so they are counted together and told apart by height. The same goes for the two strokes of a tanween.
- **Mistakes shared by both sources.** The drawings and the text both come from the King Fahd Complex. This checks that they agree, not that either is right.
- **How it looks.** Shapes are compared before a browser draws them.

A person who knows the mushaf should still review the pages before they are published.
