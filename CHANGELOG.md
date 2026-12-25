# Changelog

## [0.57.0](https://github.com/gradienthealth/repostyle/compare/repostyle-v0.56.0...repostyle-v0.57.0) (2026-12-25)


### Features

* **NO-ISSUE:** keep the standard's spelling of DICOM attribute names in TypeScript ([#271](https://github.com/gradienthealth/repostyle/issues/271)) ([0e90522](https://github.com/gradienthealth/repostyle/commit/0e9052232e0477dfcdecd7ee608a9bf729066ecf))

## [0.56.0](https://github.com/gradienthealth/repostyle/compare/repostyle-v0.55.0...repostyle-v0.56.0) (2026-12-25)


### Features

* **NO-ISSUE:** check TypeScript names, JSDoc tags, and test waits ([#270](https://github.com/gradienthealth/repostyle/issues/270)) ([1d1c55d](https://github.com/gradienthealth/repostyle/commit/1d1c55d2cd83727cd57254059a3de5d1225f56c8))
* **NO-ISSUE:** read TypeScript comments and JSDoc ([#268](https://github.com/gradienthealth/repostyle/issues/268)) ([0acb0bf](https://github.com/gradienthealth/repostyle/commit/0acb0bf94dec34dcb2cfde786d70e0e4757e1dda))

## [0.55.0](https://github.com/gradienthealth/repostyle/compare/repostyle-v0.54.0...repostyle-v0.55.0) (2026-12-25)


### Features

* **NO-ISSUE:** add a shared oxlint base and a TypeScript guide ([#266](https://github.com/gradienthealth/repostyle/issues/266)) ([0788122](https://github.com/gradienthealth/repostyle/commit/07881228ff5a25204d5121c4c8f1e9ad309818f2))

## [0.54.0](https://github.com/gradienthealth/repostyle/compare/repostyle-v0.53.0...repostyle-v0.54.0) (2026-12-11)


### Features

* **NO-ISSUE:** flag the future annotations import on Python 3.14 targets ([#262](https://github.com/gradienthealth/repostyle/issues/262)) ([5a2fdf1](https://github.com/gradienthealth/repostyle/commit/5a2fdf1baca4aee5e55fedfb79887350a4a56b63))

## [0.53.0](https://github.com/gradienthealth/repostyle/compare/repostyle-v0.52.0...repostyle-v0.53.0) (2026-12-11)


### ⚠ BREAKING CHANGES

* **NO-ISSUE:** remove the deprecated --diff mode ([#257](https://github.com/gradienthealth/repostyle/issues/257))

### Features

* **NO-ISSUE:** remove the deprecated --diff mode ([#257](https://github.com/gradienthealth/repostyle/issues/257)) ([c758512](https://github.com/gradienthealth/repostyle/commit/c758512ec03b3a7925b0d2f440ff7e644c25300a))


### Bug Fixes

* **NO-ISSUE:** skip a conftest.py that is not UTF-8 instead of crashing RS060 ([#253](https://github.com/gradienthealth/repostyle/issues/253)) ([8282857](https://github.com/gradienthealth/repostyle/commit/8282857f864c5cd73911f64c516aeae91483b5cf))
* **NO-ISSUE:** stop RS019 reading deferred class annotations as body uses ([#254](https://github.com/gradienthealth/repostyle/issues/254)) ([151303f](https://github.com/gradienthealth/repostyle/commit/151303fc0207d534dae8f2abe3c77635fe0bdac9))


### Performance Improvements

* **NO-ISSUE:** cache config lookups and share the tree walk within a scan ([#256](https://github.com/gradienthealth/repostyle/issues/256)) ([8880612](https://github.com/gradienthealth/repostyle/commit/888061213cc97e53ac4774e453b36dd20fac8602))
* **NO-ISSUE:** run the package rules as worker tasks ([#255](https://github.com/gradienthealth/repostyle/issues/255)) ([5bb5793](https://github.com/gradienthealth/repostyle/commit/5bb5793378751a6ab881c8c197639d1799bd62bf))

## [0.52.0](https://github.com/gradienthealth/repostyle/compare/repostyle-v0.51.0...repostyle-v0.52.0) (2026-12-10)


### Features

* **NO-ISSUE:** read name bindings with Python's own scoping rules ([#249](https://github.com/gradienthealth/repostyle/issues/249)) ([533302e](https://github.com/gradienthealth/repostyle/commit/533302e59d14b91165ed21403ede458bc60749a8))


### Bug Fixes

* **NO-ISSUE:** treat only test_-prefixed functions as tests in RS013-RS016 ([#250](https://github.com/gradienthealth/repostyle/issues/250)) ([8159b91](https://github.com/gradienthealth/repostyle/commit/8159b914635d75ddce436fa06d0776598edfd1ec))

## [0.51.0](https://github.com/gradienthealth/repostyle/compare/repostyle-v0.50.1...repostyle-v0.51.0) (2026-12-10)


### Features

* **NO-ISSUE:** raise the default module size limit to 400 code lines ([#244](https://github.com/gradienthealth/repostyle/issues/244)) ([c4f06e6](https://github.com/gradienthealth/repostyle/commit/c4f06e6b71dba9f3000866bb58e0cb8d0600f887))


### Performance Improvements

* **NO-ISSUE:** lint files in worker processes and run the hook in one process ([#240](https://github.com/gradienthealth/repostyle/issues/240)) ([a712ba9](https://github.com/gradienthealth/repostyle/commit/a712ba9df8878e32935a2e59cbfc0dd8cdc424fb))
* **NO-ISSUE:** parse each file once per lint call ([#237](https://github.com/gradienthealth/repostyle/issues/237)) ([416e91a](https://github.com/gradienthealth/repostyle/commit/416e91ab04181dc54c7c820dcb2c1f0f2816ccae))
* **NO-ISSUE:** skip work the twelve slowest per-file rules cannot need ([#238](https://github.com/gradienthealth/repostyle/issues/238)) ([3eafd4d](https://github.com/gradienthealth/repostyle/commit/3eafd4d061c7adad8788d5b8da2ea1576df29d0f))

## [0.50.1](https://github.com/gradienthealth/repostyle/compare/repostyle-v0.50.0...repostyle-v0.50.1) (2026-12-10)


### Bug Fixes

* **PROC-4641:** lint each project with its own settings in a mixed run ([#234](https://github.com/gradienthealth/repostyle/issues/234)) ([0817683](https://github.com/gradienthealth/repostyle/commit/08176837428fef2a6479d4fbc8a9bb2b0430ab19))
* **PROC-4687:** fail on unreadable configs and use each project's baseline ([#236](https://github.com/gradienthealth/repostyle/issues/236)) ([a3b747a](https://github.com/gradienthealth/repostyle/commit/a3b747a717e255b6b1a3a53037506579225ad7ae))

## [0.50.0](https://github.com/gradienthealth/repostyle/compare/repostyle-v0.49.0...repostyle-v0.50.0) (2026-12-10)


### ⚠ BREAKING CHANGES

* **PROC-4644:** repostyle and its pre-commit hooks now need `python3.14` on `PATH`.

### Features

* **PROC-4624:** flag duplicate enums and type aliases in a package ([#230](https://github.com/gradienthealth/repostyle/issues/230)) ([8ec7f06](https://github.com/gradienthealth/repostyle/commit/8ec7f0689ce7cddf94c7e9f77466c7cf3b594901))
* **PROC-4644:** require Python 3.14 to run repostyle and report unparsable files ([#233](https://github.com/gradienthealth/repostyle/issues/233)) ([a838a80](https://github.com/gradienthealth/repostyle/commit/a838a807adbcd07276265537dedb9fec30a9c3b8))


### Bug Fixes

* **PROC-4642:** treat renamed and copied files as unchanged in --diff ([#229](https://github.com/gradienthealth/repostyle/issues/229)) ([7679763](https://github.com/gradienthealth/repostyle/commit/7679763a2fe43978150bdaebc493e537ef822b51))
* **PROC-4643:** report invalid integer settings as config errors ([#228](https://github.com/gradienthealth/repostyle/issues/228)) ([333ea1b](https://github.com/gradienthealth/repostyle/commit/333ea1bd90c2a000f1a7317cb8f0cc364b21ffff))


### Documentation

* **NO-ISSUE:** match the add-a-rule steps to the current registry layout ([#232](https://github.com/gradienthealth/repostyle/issues/232)) ([1422b41](https://github.com/gradienthealth/repostyle/commit/1422b417dce63c86671206dbecb37726528ca7ac))

## [0.49.0](https://github.com/gradienthealth/repostyle/compare/repostyle-v0.48.0...repostyle-v0.49.0) (2026-12-10)


### Features

* **PROC-4625:** warn when a package holds too many modules ([#226](https://github.com/gradienthealth/repostyle/issues/226)) ([6df0ea7](https://github.com/gradienthealth/repostyle/commit/6df0ea77859c0b8ad1628017e73401aa289e27fe))

## [0.48.0](https://github.com/gradienthealth/repostyle/compare/repostyle-v0.47.1...repostyle-v0.48.0) (2026-12-09)


### Features

* **PROC-4623:** flag TYPE_CHECKING blocks that guard only standard-library imports ([#222](https://github.com/gradienthealth/repostyle/issues/222)) ([587a90d](https://github.com/gradienthealth/repostyle/commit/587a90d0e38afea5956b9d441d59072ce6dac2a3))
* **PROC-4626:** keep application Protocols in port modules ([#221](https://github.com/gradienthealth/repostyle/issues/221)) ([7f0ade1](https://github.com/gradienthealth/repostyle/commit/7f0ade103468ad9fd925a493625d8d933fce32fe))

## [0.47.1](https://github.com/gradienthealth/repostyle/compare/repostyle-v0.47.0...repostyle-v0.47.1) (2026-12-09)


### Bug Fixes

* **NO-ISSUE:** create docs/ in a style-sync consumer that lacks it ([#217](https://github.com/gradienthealth/repostyle/issues/217)) ([ffe3b4f](https://github.com/gradienthealth/repostyle/commit/ffe3b4fc42ac8446a73cc9d74b50ceca0e335e49))
* **PROC-4594:** type-check repostyle strictly and reject malformed rule settings ([#220](https://github.com/gradienthealth/repostyle/issues/220)) ([2bbe527](https://github.com/gradienthealth/repostyle/commit/2bbe5277225f72deb122d6e425d1d38acdc7db2d))


### Documentation

* **NO-ISSUE:** retire gcp-naming.md and sync the judgment canon only where a repo keeps it ([#219](https://github.com/gradienthealth/repostyle/issues/219)) ([7f21f08](https://github.com/gradienthealth/repostyle/commit/7f21f08ec4f0acc84aca021983c3408c7eaa7ab0))

## [0.47.0](https://github.com/gradienthealth/repostyle/compare/repostyle-v0.46.0...repostyle-v0.47.0) (2026-12-09)


### Features

* **PROC-4605:** report parameters discarded with a leading del ([#215](https://github.com/gradienthealth/repostyle/issues/215)) ([636eaf9](https://github.com/gradienthealth/repostyle/commit/636eaf96f6d2a6f9bbdca5426f9d6fa383418673))

## [0.46.0](https://github.com/gradienthealth/repostyle/compare/repostyle-v0.45.0...repostyle-v0.46.0) (2026-12-09)


### Features

* **PROC-4603:** require Final on public module-level constants ([#213](https://github.com/gradienthealth/repostyle/issues/213)) ([b81dc8a](https://github.com/gradienthealth/repostyle/commit/b81dc8ac9d6777ab29244eef2567d9a212e3013c))

## [0.45.0](https://github.com/gradienthealth/repostyle/compare/repostyle-v0.44.0...repostyle-v0.45.0) (2026-12-09)


### Features

* **PROC-4593:** select ARG, SLF, EM, FURB, and A in the shared ruff base ([#211](https://github.com/gradienthealth/repostyle/issues/211)) ([a7df5d9](https://github.com/gradienthealth/repostyle/commit/a7df5d9ec732e1d3061d5fd244d3b1f0b458d0aa))

## [0.44.0](https://github.com/gradienthealth/repostyle/compare/repostyle-v0.43.0...repostyle-v0.44.0) (2026-12-09)


### Features

* **PROC-4590:** flag public functions and frozen dataclasses that expose mutable containers ([#210](https://github.com/gradienthealth/repostyle/issues/210)) ([29cba00](https://github.com/gradienthealth/repostyle/commit/29cba00770e9b131924b8f5a5128c3adbf3608ca))


### Bug Fixes

* **PROC-4581:** flag every RS079 record tuple, whatever consumes it ([#208](https://github.com/gradienthealth/repostyle/issues/208)) ([c01ec4f](https://github.com/gradienthealth/repostyle/commit/c01ec4f06ac627c3cc334c74ff4a417a736151d2))

## [0.43.0](https://github.com/gradienthealth/repostyle/compare/repostyle-v0.42.2...repostyle-v0.43.0) (2026-12-09)


### Features

* **PROC-4581:** flag argument mutation and records unpacked into tuples ([#206](https://github.com/gradienthealth/repostyle/issues/206)) ([68bc18e](https://github.com/gradienthealth/repostyle/commit/68bc18e019495677fb4c36eaea90ab8a297a6bf1))

## [0.42.2](https://github.com/gradienthealth/repostyle/compare/repostyle-v0.42.1...repostyle-v0.42.2) (2026-12-05)


### Bug Fixes

* **NO-ISSUE:** treat exception classes and types in public signatures as public in RS029 ([#204](https://github.com/gradienthealth/repostyle/issues/204)) ([df44764](https://github.com/gradienthealth/repostyle/commit/df44764d1aa405b890d015f9e7624fc989b6c17b))

## [0.42.1](https://github.com/gradienthealth/repostyle/compare/repostyle-v0.42.0...repostyle-v0.42.1) (2026-12-05)


### Bug Fixes

* **NO-ISSUE:** flag from-imports of banned modules in RS017 ([#202](https://github.com/gradienthealth/repostyle/issues/202)) ([317e0c4](https://github.com/gradienthealth/repostyle/commit/317e0c44b1ff6ba5d015a994c1f7b7a0d9ef830b))

## [0.42.0](https://github.com/gradienthealth/repostyle/compare/repostyle-v0.41.0...repostyle-v0.42.0) (2026-12-05)


### ⚠ BREAKING CHANGES

* **NO-ISSUE:** check private imports in tests by default ([#201](https://github.com/gradienthealth/repostyle/issues/201))
* **NO-ISSUE:** honor __all__ only on public modules in RS029, check constants, and flag test-only names (RS077) ([#200](https://github.com/gradienthealth/repostyle/issues/200))
* **NO-ISSUE:** flag a public type name defined in two modules of a package ([#199](https://github.com/gradienthealth/repostyle/issues/199))

### Features

* **NO-ISSUE:** check private imports in tests by default ([#201](https://github.com/gradienthealth/repostyle/issues/201)) ([c732b94](https://github.com/gradienthealth/repostyle/commit/c732b94950910030401a3424b5cab62a0c582264))
* **NO-ISSUE:** flag a digest taken over dataclasses.asdict, vars, or __dict__ (RS076) ([#196](https://github.com/gradienthealth/repostyle/issues/196)) ([f51d640](https://github.com/gradienthealth/repostyle/commit/f51d6405b09351094f519ed7863ff75ea2c2a2fe))
* **NO-ISSUE:** flag a public type name defined in two modules of a package ([#199](https://github.com/gradienthealth/repostyle/issues/199)) ([cc6faa1](https://github.com/gradienthealth/repostyle/commit/cc6faa19ea1140eba130a50a292420410c7c4913))
* **NO-ISSUE:** honor __all__ only on public modules in RS029, check constants, and flag test-only names (RS077) ([#200](https://github.com/gradienthealth/repostyle/issues/200)) ([749ae45](https://github.com/gradienthealth/repostyle/commit/749ae45f5af7e8a92c74bd9d8baf75050069dd33))
* **NO-ISSUE:** let a repository hold its tests to RS048's private-import boundary ([#197](https://github.com/gradienthealth/repostyle/issues/197)) ([47480ef](https://github.com/gradienthealth/repostyle/commit/47480effc22f4c0da87a4ad4579a8b4c7c5d659e))

## [0.41.0](https://github.com/gradienthealth/repostyle/compare/repostyle-v0.40.0...repostyle-v0.41.0) (2026-11-28)


### Features

* **NO-ISSUE:** ask for a docstring on complexity alone and let Args: list only the parameters that need words ([#194](https://github.com/gradienthealth/repostyle/issues/194)) ([093309d](https://github.com/gradienthealth/repostyle/commit/093309d0337b630667a2ba5540977c35a81aa3c5))

## [0.40.0](https://github.com/gradienthealth/repostyle/compare/repostyle-v0.39.0...repostyle-v0.40.0) (2026-11-28)


### ⚠ BREAKING CHANGES

* **NO-ISSUE:** drop the interrogate docstring-coverage gate ([#192](https://github.com/gradienthealth/repostyle/issues/192))

### Features

* **NO-ISSUE:** drop the interrogate docstring-coverage gate ([#192](https://github.com/gradienthealth/repostyle/issues/192)) ([83badcd](https://github.com/gradienthealth/repostyle/commit/83badcdd990b28e6daa7cfe8adbd8ab9048f4de7))

## [0.39.0](https://github.com/gradienthealth/repostyle/compare/repostyle-v0.38.0...repostyle-v0.39.0) (2026-11-20)


### Features

* **PROC-4133:** flag collaborators built from forwarded settings ([#190](https://github.com/gradienthealth/repostyle/issues/190)) ([ad01211](https://github.com/gradienthealth/repostyle/commit/ad01211f940055009699e0672695a9a43cecbb9e))

## [0.38.0](https://github.com/gradienthealth/repostyle/compare/repostyle-v0.37.0...repostyle-v0.38.0) (2026-11-13)


### Features

* **NO-ISSUE:** fill prose split across adjacent string literals ([#188](https://github.com/gradienthealth/repostyle/issues/188)) ([fe8552c](https://github.com/gradienthealth/repostyle/commit/fe8552c934b40538937c89141ddaa52ee6d16b52))

## [0.37.0](https://github.com/gradienthealth/repostyle/compare/repostyle-v0.36.0...repostyle-v0.37.0) (2026-10-09)


### Features

* **NO-ISSUE:** ask an empty Java catch block for its reason ([#184](https://github.com/gradienthealth/repostyle/issues/184)) ([ff26892](https://github.com/gradienthealth/repostyle/commit/ff26892874bbd1d493c55c2ef09df2f9e351c86c))
* **NO-ISSUE:** flag record fields described in the class docstring ([#177](https://github.com/gradienthealth/repostyle/issues/177)) ([1d8f448](https://github.com/gradienthealth/repostyle/commit/1d8f448647fadce78e9a493046996730efa9fe5b))
* **NO-ISSUE:** grade Javadoc with the docstring prose rules ([#181](https://github.com/gradienthealth/repostyle/issues/181)) ([9af9a35](https://github.com/gradienthealth/repostyle/commit/9af9a358e5675782ee022bddb775f1d71607c8f8))
* **NO-ISSUE:** hold JUnit tests to the house test rules ([#186](https://github.com/gradienthealth/repostyle/issues/186)) ([bddb222](https://github.com/gradienthealth/repostyle/commit/bddb222d03b0ae65be282faf806815ddec5a781c))
* **NO-ISSUE:** read Java comments behind an opt-in languages key ([#180](https://github.com/gradienthealth/repostyle/issues/180)) ([01d76cb](https://github.com/gradienthealth/repostyle/commit/01d76cb9807ef561a777b2638d5527bafcee8648))
* **NO-ISSUE:** read settings from a repostyle.toml ([#183](https://github.com/gradienthealth/repostyle/issues/183)) ([816c03b](https://github.com/gradienthealth/repostyle/commit/816c03bc6b8b9842b251556d1ff0ed1b1e25bfc6))
* **NO-ISSUE:** scan Java declarations and give code rules Java checks ([#182](https://github.com/gradienthealth/repostyle/issues/182)) ([caa7b77](https://github.com/gradienthealth/repostyle/commit/caa7b77dc2f893f94547db8bbcfd8039f598170b))
* **NO-ISSUE:** settle the Java Javadoc, assertion, and documentation conventions ([#185](https://github.com/gradienthealth/repostyle/issues/185)) ([55817c9](https://github.com/gradienthealth/repostyle/commit/55817c913fedb65fd7b13f45367dd3606d647235))

## [0.36.0](https://github.com/gradienthealth/repostyle/compare/repostyle-v0.35.0...repostyle-v0.36.0) (2026-10-02)


### Features

* **NO-ISSUE:** reject inline numbered lists ([#175](https://github.com/gradienthealth/repostyle/issues/175)) ([4557bab](https://github.com/gradienthealth/repostyle/commit/4557bab82a9fa30a65a84f370fb73a6ab245fdca))

## [0.35.0](https://github.com/gradienthealth/repostyle/compare/repostyle-v0.34.0...repostyle-v0.35.0) (2026-09-27)


### Features

* **NO-ISSUE:** skip the baseline sync for repos that opt out ([#173](https://github.com/gradienthealth/repostyle/issues/173)) ([2a1dafb](https://github.com/gradienthealth/repostyle/commit/2a1dafbf4d35542875219b8fa527cda9b116853e))

## [0.34.0](https://github.com/gradienthealth/repostyle/compare/repostyle-v0.33.0...repostyle-v0.34.0) (2026-09-26)


### Features

* **NO-ISSUE:** add configurable test module size warnings ([#165](https://github.com/gradienthealth/repostyle/issues/165)) ([a385abc](https://github.com/gradienthealth/repostyle/commit/a385abcb03511ac8f23395bd1ff92f104db1307a))
* **NO-ISSUE:** add native test reuse warnings ([#166](https://github.com/gradienthealth/repostyle/issues/166)) ([b5a8b76](https://github.com/gradienthealth/repostyle/commit/b5a8b7686ac0e7f507579fbb7dca810e42ef0000))
* **NO-ISSUE:** add source module size warnings ([#168](https://github.com/gradienthealth/repostyle/issues/168)) ([8fb0c93](https://github.com/gradienthealth/repostyle/commit/8fb0c935146f16a8e47e25bbccb6c0b5226a4b6e))

## [0.33.0](https://github.com/gradienthealth/repostyle/compare/repostyle-v0.32.0...repostyle-v0.33.0) (2026-09-14)


### Features

* keep advisory lint rules non-blocking ([#162](https://github.com/gradienthealth/repostyle/issues/162)) ([5797678](https://github.com/gradienthealth/repostyle/commit/579767829febabcd1344739a99e7edb7fec06bb2))


### Bug Fixes

* **NO-ISSUE:** detect unnamed exception prose ([#164](https://github.com/gradienthealth/repostyle/issues/164)) ([155c22a](https://github.com/gradienthealth/repostyle/commit/155c22a94ab4367b5559969f879b17d93d2bd837))

## [0.32.0](https://github.com/gradienthealth/repostyle/compare/repostyle-v0.31.1...repostyle-v0.32.0) (2026-08-28)


### Features

* **NO-ISSUE:** fill YAML folded-scalar prose under RS009 ([#159](https://github.com/gradienthealth/repostyle/issues/159)) ([912b7e1](https://github.com/gradienthealth/repostyle/commit/912b7e14442ef82209a13da736083c67aefe2aa0))


### Bug Fixes

* **NO-ISSUE:** move the folded-scalar return narration into Returns: sections ([#161](https://github.com/gradienthealth/repostyle/issues/161)) ([71732dc](https://github.com/gradienthealth/repostyle/commit/71732dc051718c8d8430a2130fb793acfad8680b))
* **NO-ISSUE:** widen RS032 past the leading "Returns" word ([#160](https://github.com/gradienthealth/repostyle/issues/160)) ([6addad2](https://github.com/gradienthealth/repostyle/commit/6addad23d5d094bfc27e9a3547bdd5d1fcdd1650))


### Documentation

* **NO-ISSUE:** rewrite the README and docs in plain prose ([#157](https://github.com/gradienthealth/repostyle/issues/157)) ([27b6feb](https://github.com/gradienthealth/repostyle/commit/27b6febf1d1cf7b4a1f12524de254a611ef1f2aa))

## [0.31.1](https://github.com/gradienthealth/repostyle/compare/repostyle-v0.31.0...repostyle-v0.31.1) (2026-08-20)


### Bug Fixes

* **NO-ISSUE:** prune nested repository checkouts from the walks ([#156](https://github.com/gradienthealth/repostyle/issues/156)) ([9ca6d08](https://github.com/gradienthealth/repostyle/commit/9ca6d0821f391dfd77056f76e327e1e398dbfd86))


### Performance Improvements

* **NO-ISSUE:** cache the per-file AST walk shared across rules ([#153](https://github.com/gradienthealth/repostyle/issues/153)) ([19c0c01](https://github.com/gradienthealth/repostyle/commit/19c0c018fe62d98dd291de6ce06905a3fe5deac5))
* **NO-ISSUE:** index cross-module references once in RS029 ([#155](https://github.com/gradienthealth/repostyle/issues/155)) ([f088086](https://github.com/gradienthealth/repostyle/commit/f088086760eaa1a3631f35d65ee2b6f6f61be21b))

## [0.31.0](https://github.com/gradienthealth/repostyle/compare/repostyle-v0.30.0...repostyle-v0.31.0) (2026-08-20)


### Features

* **NO-ISSUE:** scope a style suppression to a statement span ([#150](https://github.com/gradienthealth/repostyle/issues/150)) ([494db59](https://github.com/gradienthealth/repostyle/commit/494db595fd314a7cdcf74f385bf80d3a7cc0989a))


### Bug Fixes

* **NO-ISSUE:** leave a dotted name out of the RS049 and RS050 prose scans ([#152](https://github.com/gradienthealth/repostyle/issues/152)) ([717291d](https://github.com/gradienthealth/repostyle/commit/717291d0ac873ef07e91c9bcbb0756f4159f2b3b))

## [0.30.0](https://github.com/gradienthealth/repostyle/compare/repostyle-v0.29.0...repostyle-v0.30.0) (2026-08-20)


### Features

* **NO-ISSUE:** walk the dot-directories the gate lints and fix their comments ([#148](https://github.com/gradienthealth/repostyle/issues/148)) ([106f9d7](https://github.com/gradienthealth/repostyle/commit/106f9d73ad5a12a305475913973253be2994d359))

## [0.29.0](https://github.com/gradienthealth/repostyle/compare/repostyle-v0.28.0...repostyle-v0.29.0) (2026-08-20)


### ⚠ BREAKING CHANGES

* **NO-ISSUE:** gate on every rule and grandfather the backlog with a baseline ([#147](https://github.com/gradienthealth/repostyle/issues/147))

### Features

* **NO-ISSUE:** ban framed-title banner comments and add a warnings-as-errors switch ([#145](https://github.com/gradienthealth/repostyle/issues/145)) ([ba3c57b](https://github.com/gradienthealth/repostyle/commit/ba3c57b07636dcd739f5c01d196edd84109ecc30))
* **NO-ISSUE:** gate on every rule and grandfather the backlog with a baseline ([#147](https://github.com/gradienthealth/repostyle/issues/147)) ([72d56d2](https://github.com/gradienthealth/repostyle/commit/72d56d2ce48d9381fb5db7b2bd4952e64775a166))

## [0.28.0](https://github.com/gradienthealth/repostyle/compare/repostyle-v0.27.0...repostyle-v0.28.0) (2026-08-19)


### Features

* **NO-ISSUE:** license under Apache-2.0 and publish to PyPI ([#142](https://github.com/gradienthealth/repostyle/issues/142)) ([b820f38](https://github.com/gradienthealth/repostyle/commit/b820f3842bc0746d4f24020aabdd97360398c15e))

## [0.27.0](https://github.com/gradienthealth/repostyle/compare/repostyle-v0.26.1...repostyle-v0.27.0) (2026-08-15)


### Features

* **NO-ISSUE:** add RS061 banning double space after sentence-ending punctuation ([#140](https://github.com/gradienthealth/repostyle/issues/140)) ([f268a68](https://github.com/gradienthealth/repostyle/commit/f268a6857f3900a0ec48b714756717baf2d3a4ea))

## [0.26.1](https://github.com/gradienthealth/repostyle/compare/repostyle-v0.26.0...repostyle-v0.26.1) (2026-08-13)


### Bug Fixes

* **NO-ISSUE:** repair RS009 column measurement and the shell comment scan ([#138](https://github.com/gradienthealth/repostyle/issues/138)) ([7239b4a](https://github.com/gradienthealth/repostyle/commit/7239b4a2394384fa66592ca819b7d1d9163bdc65))

## [0.26.0](https://github.com/gradienthealth/repostyle/compare/repostyle-v0.25.0...repostyle-v0.26.0) (2026-08-13)


### Features

* **NO-ISSUE:** add the docstring section vocabulary, order, alias, and duplicate rules ([#135](https://github.com/gradienthealth/repostyle/issues/135)) ([8452dd8](https://github.com/gradienthealth/repostyle/commit/8452dd874c5ffaf7c7129df38d8760531b3beed2))
* **NO-ISSUE:** flag a test that restates one repo file's literals ([#137](https://github.com/gradienthealth/repostyle/issues/137)) ([d62ff6f](https://github.com/gradienthealth/repostyle/commit/d62ff6f63e6f196f472ee2805a71d6117b6fc8ff))

## [0.25.0](https://github.com/gradienthealth/repostyle/compare/repostyle-v0.24.0...repostyle-v0.25.0) (2026-08-09)


### Features

* **NO-ISSUE:** add bullet-casing, dash-standard, and banner-comment rules ([#133](https://github.com/gradienthealth/repostyle/issues/133)) ([c430528](https://github.com/gradienthealth/repostyle/commit/c430528a124717c708ef15f3ecf769ec9f63c315))

## [0.24.0](https://github.com/gradienthealth/repostyle/compare/repostyle-v0.23.0...repostyle-v0.24.0) (2026-08-09)


### Features

* **NO-ISSUE:** add RS052 flagging an over-broad except tuple ([#130](https://github.com/gradienthealth/repostyle/issues/130)) ([84e1cf4](https://github.com/gradienthealth/repostyle/commit/84e1cf41f65efd4afc5584d0f544add87be58a3b))
* **NO-ISSUE:** make the RS002 test-naming scope configurable ([#131](https://github.com/gradienthealth/repostyle/issues/131)) ([399b328](https://github.com/gradienthealth/repostyle/commit/399b32838450227bc9d4c0624afbf879e038adeb))

## [0.23.0](https://github.com/gradienthealth/repostyle/compare/repostyle-v0.22.0...repostyle-v0.23.0) (2026-07-19)


### Features

* **PROC-2524:** default the exported shfmt hook to 2-space indent ([#127](https://github.com/gradienthealth/repostyle/issues/127)) ([65e159d](https://github.com/gradienthealth/repostyle/commit/65e159dc89692d1a956ba46251f646458bfabfbd))

## [0.22.0](https://github.com/gradienthealth/repostyle/compare/repostyle-v0.21.0...repostyle-v0.22.0) (2026-07-19)


### Features

* **PROC-2517:** add RS049 acronym-casing-in-prose rule ([#121](https://github.com/gradienthealth/repostyle/issues/121)) ([cf55181](https://github.com/gradienthealth/repostyle/commit/cf551818d6a8497c018c04302af1d07ededf1f6c))
* **PROC-2518:** add RS050 flagging disfavored Google Cloud names in prose ([#123](https://github.com/gradienthealth/repostyle/issues/123)) ([be13489](https://github.com/gradienthealth/repostyle/commit/be13489af35bb89007697c32c00e6b16b96a670d))
* **PROC-2520:** add RS051 flagging bare Google Cloud id parameters ([#124](https://github.com/gradienthealth/repostyle/issues/124)) ([ac06d0b](https://github.com/gradienthealth/repostyle/commit/ac06d0b506da02751bb0ed6ec791020793754854))
* **PROC-2522:** add shellcheck and shfmt to the exported gate suite ([#125](https://github.com/gradienthealth/repostyle/issues/125)) ([589d198](https://github.com/gradienthealth/repostyle/commit/589d19892d288fe395d246318d7d3abd9a1e1f66))

## [0.21.0](https://github.com/gradienthealth/repostyle/compare/repostyle-v0.20.1...repostyle-v0.21.0) (2026-07-18)


### Features

* **DEV-1523:** skip gitignored trees under respect-gitignore ([#116](https://github.com/gradienthealth/repostyle/issues/116)) ([f186d93](https://github.com/gradienthealth/repostyle/commit/f186d934fff5ae28991ad004a3bb64f1ee5d9d34))
* **NO-ISSUE:** add RS048 flagging cross-package private imports ([#118](https://github.com/gradienthealth/repostyle/issues/118)) ([df6b610](https://github.com/gradienthealth/repostyle/commit/df6b61029b1193e32db5b90f79314728980c4ce7))

## [0.20.1](https://github.com/gradienthealth/repostyle/compare/repostyle-v0.20.0...repostyle-v0.20.1) (2026-07-18)


### Bug Fixes

* **DEV-1522:** prune vendored trees so repostyle doesn't hang on venv-heavy repos ([#114](https://github.com/gradienthealth/repostyle/issues/114)) ([e8b9d6a](https://github.com/gradienthealth/repostyle/commit/e8b9d6a8cb2633d033891f8475bbec09e796e0f2))

## [0.20.0](https://github.com/gradienthealth/repostyle/compare/repostyle-v0.19.0...repostyle-v0.20.0) (2026-07-18)


### Features

* **NO-ISSUE:** add RS042–RS047 and expand the shared ruff base ([4a7f8c1](https://github.com/gradienthealth/repostyle/commit/4a7f8c1d0f1f288b5fb2e614059763d7b93e7921))
* **NO-ISSUE:** promote chosen advisory rules to error via the `error` config key ([#110](https://github.com/gradienthealth/repostyle/issues/110)) ([c5ec0c4](https://github.com/gradienthealth/repostyle/commit/c5ec0c44114c018a8eec0d0788a83ff4e638baae))

## [0.19.0](https://github.com/gradienthealth/repostyle/compare/repostyle-v0.18.1...repostyle-v0.19.0) (2026-07-15)


### Features

* **NO-ISSUE:** add RS041 flagging a raise narrated in docstring prose ([#108](https://github.com/gradienthealth/repostyle/issues/108)) ([274cce2](https://github.com/gradienthealth/repostyle/commit/274cce251e4b3410562d1c627a279b975728ec60))


### Bug Fixes

* **NO-ISSUE:** treat nosec and codespell comments as directives ([#106](https://github.com/gradienthealth/repostyle/issues/106)) ([f882eee](https://github.com/gradienthealth/repostyle/commit/f882eee4bbe4cb50ff6e94053e678637df451fc9))

## [0.18.1](https://github.com/gradienthealth/repostyle/compare/repostyle-v0.18.0...repostyle-v0.18.1) (2026-07-13)


### Documentation

* **NO-ISSUE:** clarify the W505 comment for diff-scoped consumers ([#104](https://github.com/gradienthealth/repostyle/issues/104)) ([f21b81c](https://github.com/gradienthealth/repostyle/commit/f21b81ca253efe89d1bfeb3eed24869f0072f6cc))

## [0.18.0](https://github.com/gradienthealth/repostyle/compare/repostyle-v0.17.0...repostyle-v0.18.0) (2026-07-10)


### Features

* **NO-ISSUE:** add cryptographic verbs to RS034's imperative set ([#101](https://github.com/gradienthealth/repostyle/issues/101)) ([3e898d3](https://github.com/gradienthealth/repostyle/commit/3e898d3315fd71d54018dedbfe404379a3c0100f))

## [0.17.0](https://github.com/gradienthealth/repostyle/compare/repostyle-v0.16.0...repostyle-v0.17.0) (2026-07-09)


### Features

* **NO-ISSUE:** add RS039 for unbackticked sibling code symbols ([#97](https://github.com/gradienthealth/repostyle/issues/97)) ([ab28653](https://github.com/gradienthealth/repostyle/commit/ab2865338c7cd2537bfb597959db31626bc7324a))
* **NO-ISSUE:** add the deeply-nested-type rule (RS040) ([#98](https://github.com/gradienthealth/repostyle/issues/98)) ([92d9734](https://github.com/gradienthealth/repostyle/commit/92d9734304cb708fc9099ac5e0da3231e0f96306))
* **NO-ISSUE:** make RS001's acronym set per-repo configurable ([#100](https://github.com/gradienthealth/repostyle/issues/100)) ([3bacd64](https://github.com/gradienthealth/repostyle/commit/3bacd6431361b505b893d0e130b5ade61d4ffdef))

## [0.16.0](https://github.com/gradienthealth/repostyle/compare/repostyle-v0.15.0...repostyle-v0.16.0) (2026-07-08)


### Features

* **NO-ISSUE:** add the RS038 tag-comment continuation-indent rule ([#95](https://github.com/gradienthealth/repostyle/issues/95)) ([70e7a35](https://github.com/gradienthealth/repostyle/commit/70e7a35773977ae96b13769395ddc19b892115cc))

## [0.15.0](https://github.com/gradienthealth/repostyle/compare/repostyle-v0.14.0...repostyle-v0.15.0) (2026-07-07)


### Features

* **NO-ISSUE:** add a native exclude path filter to repostyle ([#94](https://github.com/gradienthealth/repostyle/issues/94)) ([6aa102b](https://github.com/gradienthealth/repostyle/commit/6aa102b848c568a592aba47634d77dd36850d310))
* **NO-ISSUE:** extend RS034's verb dictionary with missed imperative openers ([#92](https://github.com/gradienthealth/repostyle/issues/92)) ([570b766](https://github.com/gradienthealth/repostyle/commit/570b766f8a8eb017b3cd0445d8afcdb5c0cfd2a1))

## [0.14.0](https://github.com/gradienthealth/repostyle/compare/repostyle-v0.13.1...repostyle-v0.14.0) (2026-07-07)


### Features

* **NO-ISSUE:** exempt tool-mandated filenames from RS033 by default ([#90](https://github.com/gradienthealth/repostyle/issues/90)) ([3af93f1](https://github.com/gradienthealth/repostyle/commit/3af93f1f0ad766508c9f63d550a3edc6da78d5eb))

## [0.13.1](https://github.com/gradienthealth/repostyle/compare/repostyle-v0.13.0...repostyle-v0.13.1) (2026-07-07)


### Documentation

* **NO-ISSUE:** unglue the RS026 code span in the judgment canon ([#87](https://github.com/gradienthealth/repostyle/issues/87)) ([7116912](https://github.com/gradienthealth/repostyle/commit/711691281dbdc7b4c8921a482d5bf61756f2b28f))

## [0.13.0](https://github.com/gradienthealth/repostyle/compare/repostyle-v0.12.0...repostyle-v0.13.0) (2026-07-06)


### Features

* **NO-ISSUE:** add RS034 to flag an imperative-mood docstring opening ([#81](https://github.com/gradienthealth/repostyle/issues/81)) ([a37c7cd](https://github.com/gradienthealth/repostyle/commit/a37c7cd063b50454884f2deffffbd82817e6bdc1))
* **NO-ISSUE:** add RS035 to flag an overlong docstring summary line ([#82](https://github.com/gradienthealth/repostyle/issues/82)) ([24ab894](https://github.com/gradienthealth/repostyle/commit/24ab894c16f15c70d94fb734550a5c37a5884482))
* **NO-ISSUE:** add RS036 to flag an unbackticked code reference in a docstring ([#84](https://github.com/gradienthealth/repostyle/issues/84)) ([1643d96](https://github.com/gradienthealth/repostyle/commit/1643d96d5d7f419dcc3ac0be4dd85342b11037ca))
* **NO-ISSUE:** add RS037 to flag a suffix glued to a code span ([#85](https://github.com/gradienthealth/repostyle/issues/85)) ([3dd9824](https://github.com/gradienthealth/repostyle/commit/3dd982456be386461345b77c09bedb62e3d95aac))
* **NO-ISSUE:** switch docstrings to descriptive mood ([#79](https://github.com/gradienthealth/repostyle/issues/79)) ([642383f](https://github.com/gradienthealth/repostyle/commit/642383fa94bbc94cd51cbc063c01442a97b42eb2))

## [0.12.0](https://github.com/gradienthealth/repostyle/compare/repostyle-v0.11.0...repostyle-v0.12.0) (2026-07-05)


### Features

* **NO-ISSUE:** add RS033 to flag non-conforming filenames ([#77](https://github.com/gradienthealth/repostyle/issues/77)) ([4330df1](https://github.com/gradienthealth/repostyle/commit/4330df1cca513c6b84e696fab7a1ea12593b8644))

## [0.11.0](https://github.com/gradienthealth/repostyle/compare/repostyle-v0.10.1...repostyle-v0.11.0) (2026-07-04)


### Features

* **NO-ISSUE:** add RS032 to flag a return value narrated in docstring prose ([#74](https://github.com/gradienthealth/repostyle/issues/74)) ([48b1dbb](https://github.com/gradienthealth/repostyle/commit/48b1dbbead93e9ad9a934c1ae427b45db44a2b3c))


### Bug Fixes

* **NO-ISSUE:** recurse into directory arguments instead of silently linting nothing ([#72](https://github.com/gradienthealth/repostyle/issues/72)) ([96f398e](https://github.com/gradienthealth/repostyle/commit/96f398eea1a535f91806a32dbc9cd56600cef221))

## [0.10.1](https://github.com/gradienthealth/repostyle/compare/repostyle-v0.10.0...repostyle-v0.10.1) (2026-07-03)


### Bug Fixes

* **NO-ISSUE:** bump the gate pins to current versions ([#70](https://github.com/gradienthealth/repostyle/issues/70)) ([9b8a7cf](https://github.com/gradienthealth/repostyle/commit/9b8a7cf86baf00472df5f9dca812c5fb4d425dc9))

## [0.10.0](https://github.com/gradienthealth/repostyle/compare/repostyle-v0.9.0...repostyle-v0.10.0) (2026-07-03)


### Features

* **NO-ISSUE:** add a gates extra for package-route consumption ([#68](https://github.com/gradienthealth/repostyle/issues/68)) ([b52f8e8](https://github.com/gradienthealth/repostyle/commit/b52f8e886411896143550d2a856c406d6891d144))

## [0.9.0](https://github.com/gradienthealth/repostyle/compare/repostyle-v0.8.0...repostyle-v0.9.0) (2026-07-03)


### Features

* **NO-ISSUE:** export the house lint gate suite as repostyle hooks ([#67](https://github.com/gradienthealth/repostyle/issues/67)) ([d8cf149](https://github.com/gradienthealth/repostyle/commit/d8cf14955434fb704617495c5680f030727fec17))
* **PROC-2381:** extend RS022 to TOML and YAML comments ([#65](https://github.com/gradienthealth/repostyle/issues/65)) ([c3ba78b](https://github.com/gradienthealth/repostyle/commit/c3ba78bcadc742bc08eb8ce24dc38e3264b63117))

## [0.8.0](https://github.com/gradienthealth/repostyle/compare/repostyle-v0.7.0...repostyle-v0.8.0) (2026-06-30)


### Features

* **PROC-2383:** relax prose fill to 79 and reflow TOML/YAML in --fix ([#64](https://github.com/gradienthealth/repostyle/issues/64)) ([86801ad](https://github.com/gradienthealth/repostyle/commit/86801ad7beafc36afe406173d340ae9cb6e342f5))


### Bug Fixes

* **PROC-2383:** keep ruff max-doc-length at 88 ([#61](https://github.com/gradienthealth/repostyle/issues/61)) ([6f64d99](https://github.com/gradienthealth/repostyle/commit/6f64d993f1e2ff99530ab48b737c1b730cb3c133))
* **PROC-2383:** set ruff max-doc-length to 72 ([#63](https://github.com/gradienthealth/repostyle/issues/63)) ([730963b](https://github.com/gradienthealth/repostyle/commit/730963b7be7c4d74f97d27dac6aae9a8eb0bc20e))

## [0.7.0](https://github.com/gradienthealth/repostyle/compare/repostyle-v0.6.0...repostyle-v0.7.0) (2026-06-30)


### ⚠ BREAKING CHANGES

* **PROC-2383:** package, console script, pre-commit hook id, config table (`[tool.pystyle]` → `[tool.repostyle]`), and release tag prefix are renamed from pystyle to repostyle; consumers must update their pins and table. The hook lints TOML/YAML comments by default, so unwrapped config comments newly fail RS009.
* **NO-ISSUE:** rename the package and module from gradient-pystyle to pystyle ([#25](https://github.com/gradienthealth/repostyle/issues/25))

### Features

* **NO-ISSUE:** add RS025 rejecting make_ outside test modules ([#30](https://github.com/gradienthealth/repostyle/issues/30)) ([7707a30](https://github.com/gradienthealth/repostyle/commit/7707a30f37f79e4e726932cf52109cc95bf5080c))
* **NO-ISSUE:** rename the package and module from gradient-pystyle to pystyle ([#25](https://github.com/gradienthealth/repostyle/issues/25)) ([909c7ef](https://github.com/gradienthealth/repostyle/commit/909c7efced3ccd26acba0d83ba5442ee86b8c085))
* **PROC-2277:** emit column offsets from gradient-pystyle violations ([e399129](https://github.com/gradienthealth/repostyle/commit/e3991294cd58ff45e9636e8c253445aeada81361))
* **PROC-2278:** add per-line and per-file suppression comments ([ba2b007](https://github.com/gradienthealth/repostyle/commit/ba2b0072bb82189e95a92fa32698e63665391ced))
* **PROC-2279:** extend --fix to the RS005 and RS030 prose rules ([#56](https://github.com/gradienthealth/repostyle/issues/56)) ([3604b6b](https://github.com/gradienthealth/repostyle/commit/3604b6b52318fde5182f1a8c2eac23cde88e3d6c))
* **PROC-2280:** add structure-aware RS009 reflow with --fix autofix ([#20](https://github.com/gradienthealth/repostyle/issues/20)) ([1c642e4](https://github.com/gradienthealth/repostyle/commit/1c642e40ea74e4c25f886e75e4a76f16b9845357))
* **PROC-2281:** add RS031 and drop RS018's parameter-count Args trigger ([#46](https://github.com/gradienthealth/repostyle/issues/46)) ([987dbba](https://github.com/gradienthealth/repostyle/commit/987dbbab39ff3c0537b3598f1e9c0238dda9fbb0))
* **PROC-2282:** enable Ruff D401 imperative-mood in the baseline ([43a89b7](https://github.com/gradienthealth/repostyle/commit/43a89b75772bb6e17d236a2fe6f33e4ad2d5ff85))
* **PROC-2301:** add complexity and size guardrails to ruff-base ([#5](https://github.com/gradienthealth/repostyle/issues/5)) ([d70c8d6](https://github.com/gradienthealth/repostyle/commit/d70c8d626026e469fa6b96fe7d946cdd8b4e53e4))
* **PROC-2302:** add cognitive-complexity and test-quality rules ([d04dc74](https://github.com/gradienthealth/repostyle/commit/d04dc746b36eaaefcb907fa67afaad1a96e392e7))
* **PROC-2303:** add the RS018 documentation-value signal ([2e8130a](https://github.com/gradienthealth/repostyle/commit/2e8130ab21781ebc4e01177284dc98c73efbf249))
* **PROC-2304:** scope lint enforcement to a PR's changed lines ([31427cb](https://github.com/gradienthealth/repostyle/commit/31427cb1eaee41878b83da174285580ba7467dfa))
* **PROC-2305:** add warn/error severity levels to gradient-pystyle rules ([439ec9c](https://github.com/gradienthealth/repostyle/commit/439ec9c829141ab38c18ea427db8fd3fa8f7904d))
* **PROC-2316:** add config-driven banned-import-by-path rule ([f24e957](https://github.com/gradienthealth/repostyle/commit/f24e9575513c7a18eb266c47d90d0b6114c2f193))
* **PROC-2318:** ban in-function imports in the shared ruff baseline ([#35](https://github.com/gradienthealth/repostyle/issues/35)) ([4bde651](https://github.com/gradienthealth/repostyle/commit/4bde65136b1d2fe281263f925fcce1befcc3047f))
* **PROC-2319:** add the RS027 too-many-positional-arguments rule ([#36](https://github.com/gradienthealth/repostyle/issues/36)) ([e3232e6](https://github.com/gradienthealth/repostyle/commit/e3232e6f1b29381b9ba74400eba23daa6b03a5ac))
* **PROC-2320:** add a module and class element-ordering rule ([#22](https://github.com/gradienthealth/repostyle/issues/22)) ([cbfc170](https://github.com/gradienthealth/repostyle/commit/cbfc1704a0fc7633f2a21a7239162a0df5962e0d))
* **PROC-2323:** add the RS029 should-be-private visibility rule ([#40](https://github.com/gradienthealth/repostyle/issues/40)) ([49bc7a3](https://github.com/gradienthealth/repostyle/commit/49bc7a3470675e07c967957a2aac206b5850bf69))
* **PROC-2325:** add agent-facing rule explanations via an explain subcommand ([#48](https://github.com/gradienthealth/repostyle/issues/48)) ([46217c3](https://github.com/gradienthealth/repostyle/commit/46217c3cbee99982ecf78f974777fcb3e19b306e))
* **PROC-2338:** add documentation-form rules for comment-vs-docstring placement ([#24](https://github.com/gradienthealth/repostyle/issues/24)) ([4117a71](https://github.com/gradienthealth/repostyle/commit/4117a71847139fc627cf576ce2ec3a84cb27fe4d))
* **PROC-2339:** add a comment-tag format rule for special comments ([#23](https://github.com/gradienthealth/repostyle/issues/23)) ([bd91110](https://github.com/gradienthealth/repostyle/commit/bd91110b6ef8904ee5d7466bfe0faf1fe67f836a))
* **PROC-2340:** add boolean-naming rules for prefix and embedded negation ([#29](https://github.com/gradienthealth/repostyle/issues/29)) ([87a3b19](https://github.com/gradienthealth/repostyle/commit/87a3b190aac2a082e06d6c6464504a36fc6aacb1))
* **PROC-2352:** add the RS028 exception-alias naming rule ([#33](https://github.com/gradienthealth/repostyle/issues/33)) ([aaab33a](https://github.com/gradienthealth/repostyle/commit/aaab33aac4fc72f4db58de9e707dbe33e7411f9e))
* **PROC-2356:** treat backticked references as atomic tokens when reflowing docstrings ([#37](https://github.com/gradienthealth/repostyle/issues/37)) ([42b42ad](https://github.com/gradienthealth/repostyle/commit/42b42ad4c496c6615af73d0dc1f8eb4bc92b9cc3))
* **PROC-2371:** add the RS030 terminal-punctuation rule for docstrings and comments ([#47](https://github.com/gradienthealth/repostyle/issues/47)) ([9270532](https://github.com/gradienthealth/repostyle/commit/927053203d0d9285021cc43bad5e91c0208e8f71))
* **PROC-2376:** enable Ruff FBT and ANN401 in the shared baseline ([#51](https://github.com/gradienthealth/repostyle/issues/51)) ([e89dc17](https://github.com/gradienthealth/repostyle/commit/e89dc17aed654bf6869ec07c5a28fd7b31a7b9fe))
* **PROC-2383:** rename to repostyle and add cross-language comment checks ([#58](https://github.com/gradienthealth/repostyle/issues/58)) ([e436d0d](https://github.com/gradienthealth/repostyle/commit/e436d0d95ae2284aa29cf06bc3eed85835959d42))


### Bug Fixes

* **NO-ISSUE:** exempt a literal sleep(0) from RS014's flaky-sleep check ([#45](https://github.com/gradienthealth/repostyle/issues/45)) ([e539aea](https://github.com/gradienthealth/repostyle/commit/e539aea5bc2d5c42951fdf24effd5d725a9d6442))
* **PROC-2356:** leave a backtick span wrapped across source lines untouched ([#38](https://github.com/gradienthealth/repostyle/issues/38)) ([7447019](https://github.com/gradienthealth/repostyle/commit/7447019679c6a6046af21772383bcf7954054876))
* **PROC-2375:** count a class body as definition-time for RS019 ordering ([#49](https://github.com/gradienthealth/repostyle/issues/49)) ([f701561](https://github.com/gradienthealth/repostyle/commit/f7015617cc50f029b07b5e594daff76a45540c23))


### Documentation

* **NO-ISSUE:** add the judgment-conventions canon ([#31](https://github.com/gradienthealth/repostyle/issues/31)) ([fa99759](https://github.com/gradienthealth/repostyle/commit/fa99759b5f599a75bcce56a58a97b22e2a8d092b))
* **NO-ISSUE:** note RS026 graduation in the boolean convention ([#53](https://github.com/gradienthealth/repostyle/issues/53)) ([03a46ed](https://github.com/gradienthealth/repostyle/commit/03a46ed0f5b20937dbdd5185ce4e7953da18c401))

## [0.6.0](https://github.com/gradienthealth/pystyle/compare/pystyle-v0.5.0...pystyle-v0.6.0) (2026-06-28)


### Features

* **PROC-2376:** enable Ruff FBT and ANN401 in the shared baseline ([#51](https://github.com/gradienthealth/pystyle/issues/51)) ([e89dc17](https://github.com/gradienthealth/pystyle/commit/e89dc17aed654bf6869ec07c5a28fd7b31a7b9fe))


### Documentation

* **NO-ISSUE:** note RS026 graduation in the boolean convention ([#53](https://github.com/gradienthealth/pystyle/issues/53)) ([03a46ed](https://github.com/gradienthealth/pystyle/commit/03a46ed0f5b20937dbdd5185ce4e7953da18c401))

## [0.5.0](https://github.com/gradienthealth/pystyle/compare/pystyle-v0.4.0...pystyle-v0.5.0) (2026-06-27)


### Features

* **PROC-2281:** add RS031 and drop RS018's parameter-count Args trigger ([#46](https://github.com/gradienthealth/pystyle/issues/46)) ([987dbba](https://github.com/gradienthealth/pystyle/commit/987dbbab39ff3c0537b3598f1e9c0238dda9fbb0))
* **PROC-2323:** add the RS029 should-be-private visibility rule ([#40](https://github.com/gradienthealth/pystyle/issues/40)) ([49bc7a3](https://github.com/gradienthealth/pystyle/commit/49bc7a3470675e07c967957a2aac206b5850bf69))
* **PROC-2325:** add agent-facing rule explanations via an explain subcommand ([#48](https://github.com/gradienthealth/pystyle/issues/48)) ([46217c3](https://github.com/gradienthealth/pystyle/commit/46217c3cbee99982ecf78f974777fcb3e19b306e))
* **PROC-2371:** add the RS030 terminal-punctuation rule for docstrings and comments ([#47](https://github.com/gradienthealth/pystyle/issues/47)) ([9270532](https://github.com/gradienthealth/pystyle/commit/927053203d0d9285021cc43bad5e91c0208e8f71))


### Bug Fixes

* **NO-ISSUE:** exempt a literal sleep(0) from RS014's flaky-sleep check ([#45](https://github.com/gradienthealth/pystyle/issues/45)) ([e539aea](https://github.com/gradienthealth/pystyle/commit/e539aea5bc2d5c42951fdf24effd5d725a9d6442))
* **PROC-2356:** leave a backtick span wrapped across source lines untouched ([#38](https://github.com/gradienthealth/pystyle/issues/38)) ([7447019](https://github.com/gradienthealth/pystyle/commit/7447019679c6a6046af21772383bcf7954054876))
* **PROC-2375:** count a class body as definition-time for RS019 ordering ([#49](https://github.com/gradienthealth/pystyle/issues/49)) ([f701561](https://github.com/gradienthealth/pystyle/commit/f7015617cc50f029b07b5e594daff76a45540c23))

## [0.4.0](https://github.com/gradienthealth/pystyle/compare/pystyle-v0.3.0...pystyle-v0.4.0) (2026-06-26)


### Features

* **NO-ISSUE:** add RS025 rejecting make_ outside test modules ([#30](https://github.com/gradienthealth/pystyle/issues/30)) ([7707a30](https://github.com/gradienthealth/pystyle/commit/7707a30f37f79e4e726932cf52109cc95bf5080c))
* **PROC-2318:** ban in-function imports in the shared ruff baseline ([#35](https://github.com/gradienthealth/pystyle/issues/35)) ([4bde651](https://github.com/gradienthealth/pystyle/commit/4bde65136b1d2fe281263f925fcce1befcc3047f))
* **PROC-2319:** add the RS027 too-many-positional-arguments rule ([#36](https://github.com/gradienthealth/pystyle/issues/36)) ([e3232e6](https://github.com/gradienthealth/pystyle/commit/e3232e6f1b29381b9ba74400eba23daa6b03a5ac))
* **PROC-2340:** add boolean-naming rules for prefix and embedded negation ([#29](https://github.com/gradienthealth/pystyle/issues/29)) ([87a3b19](https://github.com/gradienthealth/pystyle/commit/87a3b190aac2a082e06d6c6464504a36fc6aacb1))
* **PROC-2352:** add the RS028 exception-alias naming rule ([#33](https://github.com/gradienthealth/pystyle/issues/33)) ([aaab33a](https://github.com/gradienthealth/pystyle/commit/aaab33aac4fc72f4db58de9e707dbe33e7411f9e))
* **PROC-2356:** treat backticked references as atomic tokens when reflowing docstrings ([#37](https://github.com/gradienthealth/pystyle/issues/37)) ([42b42ad](https://github.com/gradienthealth/pystyle/commit/42b42ad4c496c6615af73d0dc1f8eb4bc92b9cc3))


### Documentation

* **NO-ISSUE:** add the judgment-conventions canon ([#31](https://github.com/gradienthealth/pystyle/issues/31)) ([fa99759](https://github.com/gradienthealth/pystyle/commit/fa99759b5f599a75bcce56a58a97b22e2a8d092b))

## [0.3.0](https://github.com/gradienthealth/pystyle/compare/pystyle-v0.2.0...pystyle-v0.3.0) (2026-06-25)


### ⚠ BREAKING CHANGES

* **NO-ISSUE:** rename the package and module from gradient-pystyle to pystyle ([#25](https://github.com/gradienthealth/pystyle/issues/25))

### Features

* **NO-ISSUE:** rename the package and module from gradient-pystyle to pystyle ([#25](https://github.com/gradienthealth/pystyle/issues/25)) ([909c7ef](https://github.com/gradienthealth/pystyle/commit/909c7efced3ccd26acba0d83ba5442ee86b8c085))
* **PROC-2277:** emit column offsets from gradient-pystyle violations ([e399129](https://github.com/gradienthealth/pystyle/commit/e3991294cd58ff45e9636e8c253445aeada81361))
* **PROC-2278:** add per-line and per-file suppression comments ([ba2b007](https://github.com/gradienthealth/pystyle/commit/ba2b0072bb82189e95a92fa32698e63665391ced))
* **PROC-2280:** add structure-aware RS009 reflow with --fix autofix ([#20](https://github.com/gradienthealth/pystyle/issues/20)) ([1c642e4](https://github.com/gradienthealth/pystyle/commit/1c642e40ea74e4c25f886e75e4a76f16b9845357))
* **PROC-2282:** enable Ruff D401 imperative-mood in the baseline ([43a89b7](https://github.com/gradienthealth/pystyle/commit/43a89b75772bb6e17d236a2fe6f33e4ad2d5ff85))
* **PROC-2301:** add complexity and size guardrails to ruff-base ([#5](https://github.com/gradienthealth/pystyle/issues/5)) ([d70c8d6](https://github.com/gradienthealth/pystyle/commit/d70c8d626026e469fa6b96fe7d946cdd8b4e53e4))
* **PROC-2302:** add cognitive-complexity and test-quality rules ([d04dc74](https://github.com/gradienthealth/pystyle/commit/d04dc746b36eaaefcb907fa67afaad1a96e392e7))
* **PROC-2303:** add the RS018 documentation-value signal ([2e8130a](https://github.com/gradienthealth/pystyle/commit/2e8130ab21781ebc4e01177284dc98c73efbf249))
* **PROC-2304:** scope lint enforcement to a PR's changed lines ([31427cb](https://github.com/gradienthealth/pystyle/commit/31427cb1eaee41878b83da174285580ba7467dfa))
* **PROC-2305:** add warn/error severity levels to gradient-pystyle rules ([439ec9c](https://github.com/gradienthealth/pystyle/commit/439ec9c829141ab38c18ea427db8fd3fa8f7904d))
* **PROC-2316:** add config-driven banned-import-by-path rule ([f24e957](https://github.com/gradienthealth/pystyle/commit/f24e9575513c7a18eb266c47d90d0b6114c2f193))
* **PROC-2320:** add a module and class element-ordering rule ([#22](https://github.com/gradienthealth/pystyle/issues/22)) ([cbfc170](https://github.com/gradienthealth/pystyle/commit/cbfc1704a0fc7633f2a21a7239162a0df5962e0d))
* **PROC-2338:** add documentation-form rules for comment-vs-docstring placement ([#24](https://github.com/gradienthealth/pystyle/issues/24)) ([4117a71](https://github.com/gradienthealth/pystyle/commit/4117a71847139fc627cf576ce2ec3a84cb27fe4d))
* **PROC-2339:** add a comment-tag format rule for special comments ([#23](https://github.com/gradienthealth/pystyle/issues/23)) ([bd91110](https://github.com/gradienthealth/pystyle/commit/bd91110b6ef8904ee5d7466bfe0faf1fe67f836a))

## [0.2.0](https://github.com/gradienthealth/gradient-pystyle/compare/gradient-pystyle-v0.1.0...gradient-pystyle-v0.2.0) (2026-06-24)


### Features

* **PROC-2301:** add complexity and size guardrails to ruff-base ([#5](https://github.com/gradienthealth/gradient-pystyle/issues/5)) ([d70c8d6](https://github.com/gradienthealth/gradient-pystyle/commit/d70c8d626026e469fa6b96fe7d946cdd8b4e53e4))
