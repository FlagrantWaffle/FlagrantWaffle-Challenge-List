pipeline {
    agent any

    environment {
        CI_BUILD_ID = "${env.BUILD_TAG.toLowerCase().replaceAll(/[^a-z0-9-]/, '-')}"
        
        CI_APP_IMAGE = "fwcl-ci:${CI_BUILD_ID}"
        CI_DB_NAME = 'fwcl_ci'
        CI_DB_USER = 'fwcl_ci'
        CI_DB_PASSWORD = 'fwcl_ci_password'
        CI_DB_CONTAINER = "fwcl-ci-db-${CI_BUILD_ID}"
        CI_DB_HOST = "${CI_DB_CONTAINER}"
        CI_DB_PORT = '5432'

        DB_NAME = "${CI_DB_NAME}"
        DB_USER = "${CI_DB_USER}"
        DB_PASSWORD = "${CI_DB_PASSWORD}"
        DB_HOST = "${CI_DB_HOST}"
        DB_PORT = "${CI_DB_PORT}"

        DISCORD_REDIRECT_URI = 'https://localhost/auth/discord/callback'

        CI_APP_CONTAINER = "fwcl-ci-app-${CI_BUILD_ID}"
        SESSION_SECRET = 'fwcl-ci-session-secret'
        SESSION_HTTPS_ONLY = 'false'

        DISCORD_CLIENT_ID = '123456789012345678'
        DISCORD_CLIENT_SECRET = 'fwcl-ci-discord-secret'

        GHCR_IMAGE = "ghcr.io/flagrantwaffle/fwcl:${CI_BUILD_ID}"

        PI_HOST = '100.83.125.70'
        PI_USER = 'flagrantwaffle'
    }


    stages {

        stage("confirm") {
            steps {
                sh 'echo "checked out successfully"'
                sh 'ls -la'
            }
        }

        stage("Test deployment connection") {
            when {
                branch 'feature/jenkins-cd'
            }
            steps {
                sshagent(credentials: ['fwcl-pi-deploy']) {
                    withCredentials([
                        string(
                            credentialsId: 'fwcl-pi-known-host',
                            variable: 'PI_KNOWN_HOST'
                        )
                    ]) {
                        sh '''
                            set +x

                            known_hosts=$(mktemp)
                            trap 'rm -f "$known_hosts"' EXIT

                            printf '%s\\n' "$PI_KNOWN_HOST" > "$known_hosts"

                            response=$(ssh -T \
                                -o BatchMode=yes \
                                -o StrictHostKeyChecking=yes \
                                -o UserKnownHostsFile="$known_hosts" \
                                -o ConnectTimeout=10 \
                                "$PI_USER@$PI_HOST" true)

                            echo "$response"
                            test "$response" = "FWCL_DEPLOY_SSH_OK"
                        '''
                    }
                }
            }
        }

        stage("python compile check") {
            steps {
                sh 'python3 -m compileall -q .'
            }
        }

        stage("install dependancies") {
            steps {
                sh 'python3 -m venv .venv'
                sh '.venv/bin/pip install --upgrade pip'
                sh '.venv/bin/pip install -r requirements.txt'
            }
        }

        stage("Linting") {
            steps {
                sh '.venv/bin/ruff check .'
            }
        }

        stage("unit tests") {
            steps {
                sh '.venv/bin/python -m pytest -v tests/test_validation.py'
            }
        }

        stage("start test database") {
            steps {
                sh '''
                    docker run -d \
                        --network fwcl-ci \
                        --name "$CI_DB_CONTAINER" \
                        -e POSTGRES_DB="$CI_DB_NAME" \
                        -e POSTGRES_USER="$CI_DB_USER" \
                        -e POSTGRES_PASSWORD="$CI_DB_PASSWORD" \
                        --health-cmd='pg_isready -h 127.0.0.1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"' \
                        --health-interval=2s \
                        --health-retries=20 \
                        postgres:18
                '''
            }
        }

        stage("wait for test database") {
            steps {
                sh '''
                    for i in $(seq 1 40); do

                        health=$(docker inspect \
                            -f '{{.State.Health.Status}}' \
                            "$CI_DB_CONTAINER")

                        if [ "$health" = "healthy" ]; then
                            echo "Database ready"
                            exit 0
                        fi

                        if [ "$health" = "unhealthy" ]; then
                            docker logs "$CI_DB_CONTAINER"
                            exit 1
                        fi

                        sleep 2
                    done

                    echo "Database readiness timeout"
                    docker logs "$CI_DB_CONTAINER"
                    exit 1
                '''
            }
        }

        stage("test database connection") {
            steps {
                sh '''
.venv/bin/python -c '
import os
import socket

host = os.environ["CI_DB_HOST"]
port = int(os.environ["CI_DB_PORT"])

with socket.create_connection((host, port), timeout=5):
    print(f"Successfully connected to {host}:{port}")
'
                '''
            }
        }

        stage("initialise test database") {
            steps {
                sh '''
                    docker exec -i "$CI_DB_CONTAINER" \
                        psql \
                        -v ON_ERROR_STOP=1 \
                        -U "$CI_DB_USER" \
                        -d "$CI_DB_NAME" \
                        < database/fwcl_schema.sql
                '''
            }
        }

        stage("endpoint tests") {
            steps {
                sh '.venv/bin/python -m pytest -v --cov=. --cov-report=term-missing --junitxml=reports/pytest.xml tests/'
            }

            post {
                always {
                    junit 'reports/pytest.xml'
                }
            }
        }


        stage("docker build") {
            steps {
                sh 'docker buildx build --platform linux/arm64 --load -t "$CI_APP_IMAGE" .'
            }
        }

        stage("start app container") {
            steps {
                sh '''
                    docker run -d \
                        --network fwcl-ci \
                        --name "$CI_APP_CONTAINER" \
                        --platform linux/arm64 \
                        -e DB_NAME \
                        -e DB_USER \
                        -e DB_PASSWORD \
                        -e DB_HOST \
                        -e DB_PORT \
                        -e DISCORD_REDIRECT_URI \
                        -e SESSION_SECRET \
                        -e SESSION_HTTPS_ONLY \
                        -e DISCORD_CLIENT_ID \
                        -e DISCORD_CLIENT_SECRET \
                        "$CI_APP_IMAGE"
                '''
            }
        }

        stage("wait for app container") {
            steps {
                sh '''
                    for i in $(seq 1 40); do

                        if [ "$(docker inspect -f '{{.State.Running}}' "$CI_APP_CONTAINER")" != "true" ]; then
                            echo "App container stopped unexpectedly"
                            docker logs "$CI_APP_CONTAINER"
                            exit 1
                        fi

                        health=$(docker inspect \
                            -f '{{.State.Health.Status}}' \
                            "$CI_APP_CONTAINER")

                        if [ "$health" = "healthy" ]; then
                            echo "App ready"
                            exit 0
                        fi

                        if [ "$health" = "unhealthy" ]; then
                            docker logs "$CI_APP_CONTAINER"
                            exit 1
                        fi

                        sleep 2
                    done

                    echo "App readiness timeout"
                    docker logs "$CI_APP_CONTAINER"
                    exit 1
                '''
            }
        }

        stage("App container smoke test") {
            steps {
                sh '''
.venv/bin/python -c '
import os
import httpx

host = os.environ["CI_APP_CONTAINER"]

response = httpx.get(f"http://{host}:8000/healthz", headers={"Host": "localhost"}, timeout=5)

assert response.status_code == 200, (
    f"Expected 200, received {response.status_code}: {response.text}"
)

assert response.json() == {"status": "ok"}, (
    f"Unexpected response body: {response.text}"
)

print("App container smoke test passed")
'
                '''
            }
        }

        stage("Publish image to GHCR") {
            when {
                anyOf {
                    branch 'feature/jenkins-cd'
                    branch 'main'
                }
            }
            steps {
                withCredentials([
                    usernamePassword(
                        credentialsId: 'fwcl-ghcr-push',
                        usernameVariable: 'GHCR_USER',
                        passwordVariable: 'GHCR_TOKEN'
                    )
                ]) {
                    sh '''
                        set +x

                        export DOCKER_CONFIG="$(mktemp -d)"
                        trap 'rm -rf "$DOCKER_CONFIG"' EXIT

                        printf '%s' "$GHCR_TOKEN" | docker login ghcr.io \
                            -u "$GHCR_USER" --password-stdin

                        docker tag "$CI_APP_IMAGE" "$GHCR_IMAGE"
                        docker push "$GHCR_IMAGE"
                    '''
                }
            }
        }

        stage("Deploy to WaffleHub") {
            when {
                branch 'main'
            }
            steps {
                input message: "Deploy ${env.GHCR_IMAGE} to production?",
                    ok: 'Deploy'

                sshagent(credentials: ['fwcl-pi-deploy']) {
                    withCredentials([
                        string(
                            credentialsId: 'fwcl-pi-known-host',
                            variable: 'PI_KNOWN_HOST'
                        )
                    ]) {
                        sh '''
                            set +x

                            known_hosts=$(mktemp)
                            trap 'rm -f "$known_hosts"' EXIT

                            printf '%s\\n' "$PI_KNOWN_HOST" > "$known_hosts"

                            ssh -T \
                                -o BatchMode=yes \
                                -o StrictHostKeyChecking=yes \
                                -o UserKnownHostsFile="$known_hosts" \
                                -o ConnectTimeout=10 \
                                "$PI_USER@$PI_HOST" "deploy $GHCR_IMAGE"
                        '''
                    }
                }
            }
        }


    }
    
    
    post {
        always {
            sh 'docker rm -f "$CI_APP_CONTAINER" || true'
            sh 'docker rm -fv "$CI_DB_CONTAINER" || true'
            sh 'docker image rm -f "$CI_APP_IMAGE" || true'
            sh 'docker image rm -f "$GHCR_IMAGE" || true'
        }
    }
}