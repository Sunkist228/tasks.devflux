// Multibranch Pipeline for Tasks Devflux Bot
// Branch -> contour: develop -> dev; main|master -> prod
pipeline {
    agent { label 'kaniko-pod' }

    environment {
        HARBOR_URL = "harbor.devflux.ru"
        REGISTRY = "${HARBOR_URL}/tasks.devflux"
        IMAGE_TAG = "${env.BUILD_NUMBER}"
        BRANCH_NAME_SAFE = "${env.BRANCH_NAME ?: 'develop'}"
        DEPLOY_STAGE = "${env.BRANCH_NAME == 'main' || env.BRANCH_NAME == 'master' ? 'prod' : 'dev'}"
        K8S_NAMESPACE = "${DEPLOY_STAGE == 'prod' ? 'tasks-devflux' : 'tasks-devflux-dev'}"
        DEPLOYS = "${env.BRANCH_NAME == 'develop' || env.BRANCH_NAME == 'main' || env.BRANCH_NAME == 'master' ? 'true' : 'false'}"

        BOT_IMAGE_NAME = "bot-${DEPLOY_STAGE}"
        BOT_FULL_IMAGE = "${REGISTRY}/${BOT_IMAGE_NAME}:${IMAGE_TAG}"

        GITOPS_REPO_URL = "https://github.com/Sunkist228/k8s-gitops.git"
        GITOPS_BRANCH = "main"
        GITOPS_CREDENTIALS_ID = "GitHub"
        GITOPS_MANIFEST_BOT_DEV = "apps/tasks-devflux-dev/deployment.yaml"
        GITOPS_MANIFEST_BOT_PROD = "apps/tasks-devflux/deployment.yaml"
    }

    stages {
        stage('Info') {
            steps {
                script {
                    env.SKIP_PIPELINE = 'false'
                    if (fileExists('VERSION')) {
                        env.PRODUCT_VERSION = readFile('VERSION').trim()
                    } else {
                        env.PRODUCT_VERSION = '0.0.0'
                    }
                    def lastCommitMessage = sh(
                        script: "git log -1 --pretty=%B",
                        returnStdout: true
                    ).trim()
                    if (lastCommitMessage.contains('[gitops][skip-ci]')) {
                        env.SKIP_PIPELINE = 'true'
                        currentBuild.description = 'Skipped by [gitops][skip-ci]'
                    }
                }
                echo "Branch: ${env.BRANCH_NAME ?: '(not set)'}"
                echo "Contour: ${DEPLOY_STAGE} | Namespace: ${K8S_NAMESPACE} | Deploy: ${DEPLOYS}"
                echo "Version: ${env.PRODUCT_VERSION}"
            }
        }

        stage('Validate Python') {
            when {
                expression { env.SKIP_PIPELINE != 'true' }
            }
            steps {
                container(name: 'python') {
                    sh '''
                    set -ex
                    pip install --quiet -r requirements.txt
                    pip install --quiet ruff
                    ruff check .
                    '''
                }
            }
        }

        stage('Build & Push Bot') {
            when {
                expression { env.SKIP_PIPELINE != 'true' }
            }
            steps {
                withCredentials([usernamePassword(credentialsId: 'harbor-user-pass', usernameVariable: 'HARBOR_USER', passwordVariable: 'HARBOR_PASS')]) {
                    container(name: 'kaniko') {
                        sh '''
                        set -ex
                        mkdir -p /kaniko/.docker
                        AUTH=$(echo -n "${HARBOR_USER}:${HARBOR_PASS}" | base64)
                        echo "{\\"auths\\": {\\"${HARBOR_URL}\\": {\\"auth\\": \\"${AUTH}\\"}}}" > /kaniko/.docker/config.json
                        /kaniko/executor \
                            --context "dir://$(pwd)" \
                            --dockerfile "Dockerfile" \
                            --destination "${BOT_FULL_IMAGE}" \
                            --destination "${REGISTRY}/${BOT_IMAGE_NAME}:latest" \
                            --snapshot-mode=redo \
                            --cache=true
                        '''
                    }
                }
            }
        }

        stage('Update GitOps Manifests') {
            when {
                allOf {
                    expression { env.SKIP_PIPELINE != 'true' }
                    expression { env.DEPLOYS == 'true' }
                }
            }
            steps {
                withCredentials([usernamePassword(credentialsId: "${GITOPS_CREDENTIALS_ID}", usernameVariable: 'GITOPS_USER', passwordVariable: 'GITOPS_PASS')]) {
                    container(name: 'python') {
                        sh '''
                        set -eux

                        apt-get update
                        apt-get install -y --no-install-recommends git ca-certificates
                        rm -rf /var/lib/apt/lists/*

                        export HOME="$(pwd)/.home"
                        mkdir -p "$HOME"
                        cat > "$HOME/.netrc" <<EOF
machine github.com
login ${GITOPS_USER}
password ${GITOPS_PASS}
EOF
                        chmod 600 "$HOME/.netrc"

                        if [ "$DEPLOY_STAGE" = "prod" ]; then
                          export GITOPS_MANIFEST_BOT="$GITOPS_MANIFEST_BOT_PROD"
                        else
                          export GITOPS_MANIFEST_BOT="$GITOPS_MANIFEST_BOT_DEV"
                        fi

                        rm -rf k8s-gitops
                        git clone --branch "$GITOPS_BRANCH" "$GITOPS_REPO_URL" k8s-gitops

                        python - <<'PY'
from pathlib import Path
import os

repo_root = Path("k8s-gitops")
bot_image = os.environ["BOT_FULL_IMAGE"]

def update_image(manifest_rel_path: str, container_name: str, image: str) -> None:
    manifest = repo_root / manifest_rel_path
    if not manifest.exists():
        print(f"SKIP: {manifest} not found")
        return
    lines = manifest.read_text(encoding="utf-8").splitlines()
    out = []
    in_target_container = False
    updated = False
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("- name:"):
            in_target_container = stripped == f"- name: {container_name}"
            out.append(line)
            continue
        if in_target_container and stripped.startswith("image:") and not updated:
            prefix = line[: line.find("image:")]
            out.append(f"{prefix}image: {image}")
            updated = True
            in_target_container = False
            continue
        out.append(line)
    if updated:
        manifest.write_text("\\n".join(out) + "\\n", encoding="utf-8")

update_image(os.environ["GITOPS_MANIFEST_BOT"], "bot", bot_image)
PY

                        cd k8s-gitops

                        git add -A
                        if git diff --cached --quiet; then
                            echo "No GitOps manifest changes detected"
                            exit 0
                        fi

                        git config user.name "jenkins-bot"
                        git config user.email "jenkins-bot@devflux.local"
                        git commit -m "ci(tasks-devflux): bump bot image to ${IMAGE_TAG} (${DEPLOY_STAGE}) [gitops][skip-ci]"
                        git push origin "$GITOPS_BRANCH"
                        '''
                    }
                }
            }
        }
    }

    post {
        success {
            echo "Pipeline success. Bot: ${BOT_FULL_IMAGE}"
        }
        failure {
            echo 'Pipeline failed.'
        }
    }
}
