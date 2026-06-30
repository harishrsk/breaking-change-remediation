# DependaFix ⚡

An automated, self-healing GitHub Action that uses the Google Antigravity SDK to resolve breaking frontend syntax changes introduced by Dependabot upgrades.

---

## The Headache

Dependabot is great for security alerts, but terrible for dev velocity. 

Upgrading a minor or major version of a frontend library (like `react-router-dom` or `lucide-react`) often introduces breaking syntax changes. The automated PR is created, the build (e.g., Vercel, Netlify, or custom CI) fails, and the PR stalls. 

Instead of building product features, senior engineers are forced to pull down branches, inspect build logs, manually refactor deprecated syntax, and push updates just to merge a package bump.

---

## How It Works

`DependaFix` runs directly in your GitHub Actions workflow and executes a self-correcting cycle:

```mermaid
graph TD
    A[Dependabot opens PR] --> B[npm run build fails]
    B --> C[DependaFix Action triggers]
    C --> D[Antigravity Agent reads stderr log]
    D --> E[Agent patches affected UI components]
    E --> F[Agent commits & pushes fixes back to PR]
    F --> G[Build runs again & passes]
```

1. **Failure Capture**: A Dependabot build fails. `DependaFix` intercepts the `stderr` logs.
2. **Agent Analysis**: Powered by Google Antigravity, the LLM-based agent parses the build logs to locate the failing file paths and identify the deprecations.
3. **Contextual Patching**: The agent refactors the outdated component syntax to match the new library version while strictly conforming to your codebase's style.
4. **Auto-Commit**: The fixed files are committed and pushed back to the Dependabot branch, re-triggering your CI/CD pipeline.

---

## Security & Sandboxing

`DependaFix` is designed with a **deny-by-default** security posture:

- **Isolated Execution**: It only triggers on branches authored by `dependabot[bot]`. It never runs on or writes directly to `main` or release branches.
- **Strict Sandbox**: Command execution is locked down. The agent can only execute `npm install`, `npm run build`, and `eslint`. 
- **Workspace-Constrained**: File system access is strictly restricted to the local workspace directory.
- **Independent Validation**: The action relies on your existing CI/CD test suite. The patch is only merged if all your pre-existing build checks, unit tests, and integration tests pass.

---

## Installation

Add `.github/workflows/dependafix.yml` to your repository:

```yaml
name: DependaFix

on:
  pull_request:
    types: [opened, synchronize, reopened]

jobs:
  fix-build:
    runs-on: ubuntu-latest
    if: github.event.pull_request.user.login == 'dependabot[bot]'
    
    permissions:
      contents: write

    steps:
      - name: Checkout Code
        uses: actions/checkout@v4
        with:
          ref: ${{ github.event.pull_request.head.ref }}
          repository: ${{ github.event.pull_request.head.repo.full_name }}
          token: ${{ secrets.GITHUB_TOKEN }}

      - name: Set up Node.js
        uses: actions/setup-node@v4
        with:
          node-version: '20'

      - name: Install Dependencies
        run: npm install

      - name: Test Build
        id: build
        run: npm run build 2> error_log.txt
        continue-on-error: true

      # If the build failed, trigger the self-healing agent
      - name: Run DependaFix Agent
        if: steps.build.outcome == 'failure'
        env:
          GEMINI_API_KEY: ${{ secrets.GEMINI_API_KEY }}
        run: |
          pip install google-antigravity
          python remediation_agent.py --error-log error_log.txt

      - name: Push Remediation Commit
        if: steps.build.outcome == 'failure'
        run: |
          git config --global user.name "github-actions[bot]"
          git config --global user.email "github-actions[bot]@users.noreply.github.com"
          git add .
          if ! git diff --staged --quiet; then
            git commit -m "fix(deps): auto-remediate breaking dependency changes"
            git push
          fi
```

*Note: Ensure you add `GEMINI_API_KEY` to your repository secrets.*
