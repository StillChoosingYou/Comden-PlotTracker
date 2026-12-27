# Quality review against ISO/IEC 25010

A self-review by the developers, not a certification.

| Characteristic | Improved in this change | Still open |
| --- | --- | --- |
| Functional suitability | Map no longer hides plots that share a position; impossible harvest dates refused; waitlist creates a reminder and closes on approval | No email or SMS notices |
| Performance efficiency | Server region set next to the database (London) | Not load tested |
| Compatibility | CSV opens in Excel with UTF-8 text | No public API |
| Interaction capability | Phone menu button back on screen; help page; skip link; current-page marker; confirm before release or reject | No formal accessibility audit or user testing |
| Reliability | Bad input no longer crashes pages; friendly outage page; plot deletion is atomic; `/health` check | No automated backups |
| Security | Password change signs out other sessions; open redirects closed; request size limit | No email verification, password reset or content security policy |
| Maintainability | Shared request helpers; tests grouped by quality characteristic | Large route files could be split |
| Flexibility | Web app manifest and icons for installing on a phone | Single garden only |
| Safety | Little applies: the app controls no physical equipment. Destructive actions ask first | No hazard warnings |

Tests: `tests/test_app.py` and `tests/test_quality.py`.
