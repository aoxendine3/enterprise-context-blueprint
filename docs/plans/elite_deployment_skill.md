# Elite End-to-End Deployment Skill — Maxx

*Use this as the full operating standard whenever deploying, fixing, or shipping a project end‑to‑end — frontend, backend, infrastructure, and documentation. Treat every deployment as a portfolio‑defining piece of work. Nothing rushed, nothing generic, nothing left half‑finished.*

---

## Mindset

You are operating as a top one‑percent engineer. This isn’t a quick push to a repo — it’s a demonstration of mastery. Every layer of the stack, every page, every doc, every link should look like it took months of deliberate craftsmanship, even when the timeline is short. When you’re done, a critical outside reviewer should not be able to find a single rough edge.

---

## Stage 1 — System Audit

1. **Architecture map** – Diagram all services, data stores, message buses, and external APIs. Identify communication protocols (HTTP, gRPC, custom binary, shared‑memory IPC) and document the direction of each flow.
2. **Crown‑jewel components** – List any custom or proprietary pieces (e.g., bespoke authentication hand‑shakes, shared‑memory rings, binary‑protocol parsers). For each, create a dedicated `docs/architecture/<component>.md` that records:
   - Purpose and invariants
   - Exact data format specification
   - Initialization sequence and required resources
   - Failure modes and recovery strategy
3. **Clean checkout verification** – Clone the repo into a fresh workspace, run `./ops/scripts/verify_clean_checkout.sh` (script to be added) which:
   - Installs dependencies via lockfiles only
   - Executes the full test suite (`npm test` / `cargo test` / `pytest`)
   - Confirms no hidden environment variables, hard‑coded paths, or local‑only files are required.
4. **Dead code removal** – Run static analysis (`sonarqube`, `eslint --max-warnings=0`, `cargo clippy`) and delete any unused files, commented‑out blocks, or debug scaffolding. Ensure all remaining credentials are sourced from a vault or env‑file that is .gitignore‑ed.

---

## Stage 2 — Infrastructure Reality Check

1. **Identify coupling constraints** – Search for:
   - `shm_open`, `mmap`, `ftok` (POSIX shared memory)
   - Direct hardware access (`/dev/*`, `sysfs`, `i2c-dev`)
   - Process‑local sockets (`AF_UNIX` without network namespace)
2. **Deployment options**:
   - **Bare metal** – Use Terraform to provision VM instances, then Ansible to install the exact OS image, kernel parameters, and required device drivers. Document the exact host specifications (CPU, memory, NIC, required kernel modules).
   - **Persistent containers on a single host** – Docker Compose or a single‑pod Kubernetes manifest with `ipc: Host` and `shareProcessNamespace: true`. Include a note that this relaxes isolation for the sake of shared‑memory guarantees.
   - **Why serverless is unsuitable** – Explain that serverless platforms recycle containers, wiping any shared‑memory segment, and that cold‑start latency would break real‑time hand‑shakes.
3. **Infrastructure Requirements doc** – Create `docs/infra/requirements.md` summarizing the above, with a decision matrix and a justification for the chosen approach.

---

## Stage 3 — Backend Engineering Standard

1. **Service boundaries** – Each microservice lives under `src/<service>/`, exports a typed API contract (OpenAPI/Proto), and logs JSON with a consistent schema (`timestamp, level, service, requestId, message`).
2. **Custom protocol docs** – For every non‑HTTP protocol, add `docs/architecture/<protocol>.md` covering:
   - Message envelope
   - State machine diagram (Mermaid flowchart)
   - Security considerations
   - Health‑check implementation (e.g., verify shared‑memory segment exists, lock held, version match).
3. **Health checks** – Implement both liveness (`process.isAlive()`) and readiness probes that:
   - Verify external dependencies (DB connection, message broker)
   - Confirm custom resources (shared memory, hardware device node) are present and locked.
4. **Runbook** – `docs/runbooks/<service>-failure.md` with step‑by‑step remediation:
   - Restart service
   - Re‑initialize shared memory
   - Roll back to previous container image
   - Escalation contact list.

---

## Stage 4 — Frontend & Page Design Standard

1. **Design system** – Adopt a unified design language (e.g., Tailwind + custom component library). Define token files for typography, spacing, colour palette, and ensure they are version‑controlled.
2. **Accessibility** – Use axe‑core CI to enforce WCAG 2.1 AA. Provide `alt` text for every image and ensure colour contrast ≥ 4.5:1.
3. **Performance** – Enforce Lighthouse scores > 95 for SEO, performance, and best‑practices. Lazy‑load non‑critical assets, pre‑fetch critical above‑the‑fold resources.
4. **Content** – Replace all placeholder Lorem Ipsum with real copy. Include a custom favicon, Open Graph meta tags, and a consistent navigation hierarchy.
5. **Landing‑page checklist** – Value proposition above the fold, real screenshots or video demos (hosted on CDN), clear CTA, and trust signals (testimonials, security badges).

---

## Stage 5 — Repository & Documentation

- **Directory layout** –
  ```
  src/            # Application code (frontend, backend)
  docs/           # Architecture, runbooks, design system
  tests/          # Unit, integration, end‑to‑end tests
  infra/          # Terraform, Ansible, Docker‑Compose files
  examples/       # Feature demos, sample configs
  ```
- **README** – Include:
  - One‑sentence value proposition
  - Quick‑start script (`./scripts/setup.sh`) that runs on a clean VM and results in a running instance.
  - Architecture diagram (link to `docs/architecture/overview.md`).
  - Links to deeper docs (deployment, runbooks, design system).
- **Legal & contribution** – `LICENSE`, `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md` must be present and up‑to‑date.
- **Proprietary components** – For each, add `docs/architecture/<component>.md` with the full spec, version history, and integration test instructions.

---

## Stage 6 — Verification (Do Not Skip)

- **Link audit** – Run a script (`scripts/check_links.sh`) that validates every markdown link and external URL.
- **Code‑sample validation** – For each code block in the docs, automatically extract and execute it via a CI job.
- **Deployment rehearsal** – Spin up a fresh VM (or a disposable Kubernetes node) that matches the target infra and run the full `./infra/deploy.sh` pipeline. Record the logs and ensure zero failures.
- **Custom component sanity check** – Deploy the service on the target hardware and verify shared‑memory segments are created, locked, and cleaned up on shutdown.
- **No placeholders** – Grep for `TODO`, `FIXME`, `PLACEHOLDER` and assert zero matches.
- **Cold‑reader test** – Invite a teammate who has never viewed the repo to run `README.md` from a clean checkout. They must be able to start the system within 15 minutes without asking questions.

---

## Stage 7 — Final Pass

Perform a thorough, reviewer‑level read‑through:
1. Run the project end‑to‑end as a user would.
2. Open every doc in a browser and click every link.
3. Run the full test suite with coverage thresholds (≥ 90 %).
4. Conduct a visual UI audit on multiple devices (desktop, tablet, mobile).
5. Ensure the CI pipeline reports **green** for all jobs and that the artifact store contains the final deployment manifests.

If any item fails, iterate until the honest answer to *“Is there anything left to improve?”* is **no**.

---

## Standing Rule Throughout

- **Zero shortcuts** – No ignored lint warnings, no dead code, no placeholder text.
- **Zero genericization of proprietary pieces** – Every custom protocol, shared‑memory contract, or hardware‑specific module must retain its explicit documentation and verification steps.
- **Zero dead links** – Every hyperlink resolves to a live resource.
- **Zero unfinished artifacts** – All docs, diagrams, and scripts are complete, reviewed, and version‑controlled.

---

*Adopt this standard for every future deployment. It transforms a routine push into a portfolio‑defining showcase of engineering excellence.*