# GitOps and CI/CD Rules for Agents

When working on this repository or any related repositories, **always follow these CI/CD and GitOps rules**. They define how we build, deploy, and manage our infrastructure.

## 1. CI/CD Architecture (Jenkins)
- **Jenkins CLI**: Agents can use the Jenkins CLI tool located at `C:\Users\korki\jenkins-cli.jar` to interact with Jenkins (e.g. checking pipelines or triggering builds). Example: `java -jar C:\Users\korki\jenkins-cli.jar -s https://jenkins.devflux.ru/ [command]`. Authentication is required.
All applications MUST have a `Jenkinsfile` defining a Multibranch Pipeline.
- **Branching to Environments:**
  - `main` or `master` branches map to the **Production** contour (`prod`).
  - `develop` branch maps to the **Development** contour (`dev`).
  - `pre-dev` branch maps to the **Pre-development** contour (`pre-dev`).
- **Pipeline Stages:**
  - **Info & Setup**: Determine versioning, namespaces, and paths. Skip pipeline if commit message contains `[gitops][skip-ci]`.
  - **Validation**: Run linters, unit tests, and coverage for changed components.
  - **Build & Push**: Use Kaniko to build Docker images contextually and push to the Harbor registry. Tags should typically correspond to the Jenkins `BUILD_NUMBER`.
  - **Update GitOps Manifests**: Clone the GitOps repository, update the image tag for the corresponding application and contour, commit, and push back to trigger Argo CD.

## 2. GitOps Delivery Contract
- **Centralized Delivery**: All runtime Kubernetes changes **MUST be delivered through the centralized GitOps repository** (`Sunkist228/k8s-gitops`) and reconciled by Argo CD.
- **No Manual Mutations**: **DO NOT** use `kubectl apply`, `kubectl edit`, or make any manual in-cluster mutations for application deployments.
- **Manifest Updates in CI**: The `Jenkinsfile` is responsible for updating the GitOps manifests automatically upon successful builds.
  - Clone target branch (e.g., `main`) of the GitOps repository.
  - Update the specific `image:` field in the appropriate deployment manifest (`apps/<app-name>/<deployment-file>.yaml` or Kustomization components).
  - Commit the change with a message indicating the component and new tag. The commit **MUST** contain the tag `[gitops][skip-ci]` to prevent circular triggers if the GitOps repo has its own pipelines.
  - Push back to the GitOps repository.

## 3. Kubernetes / Argo CD Rules
- **Repository Structure**: Any new application added to the GitOps repository must include:
  - Manifests under `apps/<app-name>/` following a Kustomize-friendly layout or standard YAML depending on environment complexity.
  - Registration in `bootstrap/apps/apps.yaml` as an Argo CD `Application` pointing to the new app directory.
- **Environment Separation**: Do not mix `dev`, `pre-dev`, and `prod` configurations. Maintain clear folder boundaries or overlay structures.

## 4. Secrets Management
- **No Plaintext Secrets**: **NEVER** commit plaintext or base64-encoded secrets into Git.
- **External Secrets**: Utilize Vault KV combined with the External Secrets Operator (`ExternalSecret` manifests). CI/CD pipelines and deployment manifests must reference these safe abstractions instead of hardcoded `Secret` data.

## 5. Development Integrity
- Identify changes before building (e.g., `git diff`) to avoid unnecessarily rebuilding contexts that haven't changed.
- Validate thoroughly before triggering a build. If tests fail, the pipeline must fail, preventing a faulty build from entering the registry or updating GitOps states.
