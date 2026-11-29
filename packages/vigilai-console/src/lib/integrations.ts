export type IntegrationKind = "github" | "gitlab" | "precommit" | "webhooks";

// Install directly from the source repository: no published package or release tag is assumed.
const install = "python -m pip install 'git+https://github.com/subhakar1999/VigilAI.git@main#subdirectory=packages/vigilai-scanner'";
export function generateIntegration(kind: IntegrationKind, branch: string, failOnGate: boolean): string {
  // Branch input is YAML data, never shell code. JSON strings are valid YAML scalars.
  const ref = JSON.stringify(branch.trim() || "main");
  const scan = `vigilai scan . --output results.sarif${failOnGate ? " --fail-on-gate" : ""}`;
  if (kind === "github") return `name: VigilAI source scan
on:
  push:
    branches: [${ref}]
  pull_request:
    branches: [${ref}]
permissions:
  contents: read
  security-events: write
jobs:
  scan:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: '3.12'
      - name: Install scanner from source
        run: ${install}
      - name: Scan source
        run: ${scan}
      - name: Upload SARIF
        if: always()
        uses: github/codeql-action/upload-sarif@v3
        with:
          sarif_file: results.sarif
`;
  if (kind === "gitlab") return `# SARIF is retained as an artifact, not a GitLab SAST-format report.
stages: [test]
vigilai_scan:
  stage: test
  image: python:3.12-slim
  before_script:
    - apt-get update && apt-get install -y --no-install-recommends git
    - ${install}
  script:
    - ${scan}
  artifacts:
    when: always
    paths: [results.sarif]
`;
  if (kind === "precommit") return `# Run the scanner across the repository, not one staged filename at a time.
repos:
  - repo: local
    hooks:
      - id: vigilai-scan
        name: VigilAI source scan
        entry: ${scan}
        language: python
        additional_dependencies:
          - 'git+https://github.com/subhakar1999/VigilAI.git@main#subdirectory=packages/vigilai-scanner'
        pass_filenames: false
        always_run: true
`;
  return JSON.stringify({
    example_only: true,
    event: "vigilai.quality_gate.failed",
    workload: "example-agent",
    quality_gate_status: "FAILED",
    note: "Payload illustration only. Outbound webhook delivery is not implemented.",
  }, null, 2) + "\n";
}
