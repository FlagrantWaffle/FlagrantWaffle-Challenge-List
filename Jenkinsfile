pipeline {
    agent any

    environment {
        CI_DB_NAME = 'fwcl_ci'
        CI_DB_USER = 'fwcl_ci'
        CI_DB_PASSWORD = 'fwcl_ci_password'
        CI_DB_CONTAINER = "fwcl-ci-db-${BUILD_NUMBER}"
        CI_DB_HOST = "fwcl-ci-db-${BUILD_NUMBER}"
        CI_DB_PORT = '5432'
    }

    stages {

        stage("confirm") {
            steps {
                sh 'echo "checked out successfully"'
                sh 'ls -la'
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

        stage("endpoint tests") {
            steps {
                sh '.venv/bin/python -m pytest -v tests/test_health.py'
                sh '.venv/bin/python -m pytest -v tests/test_admin.py'
            }
        }

        stage("docker build") {
            steps {
                sh 'docker build -t fwcl-ci:$BUILD_NUMBER .'
            }
        }
    }

    post {
        always {
            sh 'docker image rm -f fwcl-ci:$BUILD_NUMBER || true'
            sh 'docker rm -f $CI_DB_CONTAINER || true'
        }
    }
}