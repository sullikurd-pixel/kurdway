# Release checklist
- [ ] Existing source imported and reviewed for secrets and licenses
- [ ] Reproducible build and tests passing
- [ ] English, Sorani RTL and Kurmanji verified
- [ ] Authentication and cross-account access tests passing
- [ ] Dependency and secret scans reviewed
- [ ] GPS privacy and media metadata removal tested
- [ ] Offline maps and route accuracy field-tested
- [ ] Moderation and hazard reporting tested
- [ ] TLS, backups, restore and rollback tested in staging
- [ ] No unresolved critical/high security findings
- [ ] Release approval documented

## Local candidate evidence (separate from production checklist)
- [x] Source inventory and backend review
- [x] Owner-reported local SQLite backup and isolated restore comparison
- [x] Owner-reported 5 pytest tests passed at 417c53e
- [x] Owner-reported seven Safari acceptance checks passed at 417c53e
- [ ] Final candidate regression rerun and live smoke check
- [ ] Exact dependency lock and vulnerability/secret scan
- [ ] Real SMTP regression and browser GPX/media edge cases
- [ ] Original logo installed and verified
- [ ] Public release approval (blocked)
