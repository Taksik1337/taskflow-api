// ============================================================================
// Jenkinsfile — декларативный пайплайн TaskFlow API (усложнённый вариант ПР4).
//
// Стадии: Checkout -> Build image -> Lint -> Unit tests -> Публикация образа
//         -> Deploy staging -> Smoke test staging -> Приёмочные тесты staging
//         -> Ручное подтверждение -> Deploy production -> Smoke test production
//         -> Очистка.
//
// Требования к агенту: метка 'docker', установленные docker + docker compose.
// Секреты не хранятся в репозитории: используются только withCredentials.
// ============================================================================

pipeline {
    agent { label 'docker' }

    options {
        timestamps()
        buildDiscarder(logRotator(numToKeepStr: '10', artifactNumToKeepStr: '5'))
        timeout(time: 30, unit: 'MINUTES')
        disableConcurrentBuilds()
        ansiColor('xterm')
    }

    parameters {
        choice(
            name: 'BRANCH',
            choices: ['main', 'develop', 'release/1.4'],
            description: 'Ветка, из которой выполняется сборка'
        )
        choice(
            name: 'IMAGE_TAG',
            choices: ['latest', 'staging', '1.4.0'],
            description: 'Тег собираемого Docker-образа'
        )
        booleanParam(
            name: 'PUBLISH_IMAGE',
            defaultValue: false,
            description: 'Публиковать образ в Docker registry (docker push)'
        )
        string(
            name: 'REGISTRY',
            defaultValue: 'registry.example.com/taskflow',
            description: 'Адрес Docker registry для публикации образа'
        )
    }

    environment {
        APP_NAME = 'taskflow-api'
        IMAGE_NAME = 'taskflow-api'
        REGISTRY_CREDENTIALS_ID = 'docker-registry'
        STAGING_URL = 'http://localhost:8081'
        PROD_URL = 'http://localhost:8080'
        DOCKER_BUILDKIT = '1'
    }

    stages {
        stage('Checkout') {
            steps {
                checkout scm
                script {
                    env.GIT_COMMIT = sh(
                        script: 'git rev-parse --short HEAD',
                        returnStdout: true
                    ).trim()
                    env.BUILD_DATE = sh(
                        script: 'date -u +%Y-%m-%dT%H:%M:%SZ',
                        returnStdout: true
                    ).trim()
                    env.APP_VERSION = sh(
                        script: "grep '^VERSION' app/version.py",
                        returnStdout: true
                    ).trim().replaceAll('^VERSION = "', '').replaceAll('"$', '')
                    env.FULL_IMAGE = "${params.REGISTRY}/taskflow-api:${params.IMAGE_TAG}"
                    currentBuild.displayName = "#${BUILD_NUMBER} ${params.IMAGE_TAG} (${env.GIT_COMMIT})"
                    currentBuild.description = "Ветка: ${params.BRANCH}; версия: ${env.APP_VERSION}"
                }
                sh 'git log -1 --pretty=format:"Коммит: %h%nАвтор: %an%nДата: %ad%nСообщение: %s"'
                echo "Собираем ${env.APP_NAME} версии ${env.APP_VERSION}, коммит ${env.GIT_COMMIT}"
            }
        }

        stage('Build image') {
            steps {
                sh """
                    docker build \\
                        --build-arg BUILD_DATE=${env.BUILD_DATE} \\
                        --build-arg GIT_COMMIT=${env.GIT_COMMIT} \\
                        -t ${env.IMAGE_NAME}:${params.IMAGE_TAG} \\
                        -t ${env.FULL_IMAGE} \\
                        -f Dockerfile .
                """
                sh "docker image inspect ${env.IMAGE_NAME}:${params.IMAGE_TAG} --format 'Размер образа: {{.Size}} байт'"
            }
        }

        stage('Lint') {
            steps {
                // flake8 внутри контейнера: на агенте не нужен локальный Python.
                sh """
                    docker run --rm \\
                        --user root \\
                        -v "\$WORKSPACE":/workspace \\
                        -w /workspace \\
                        ${env.IMAGE_NAME}:${params.IMAGE_TAG} \\
                        sh -c 'pip install --no-cache-dir -q -r requirements-dev.txt && flake8 app tests --max-line-length=120'
                """
            }
        }

        stage('Unit tests') {
            steps {
                sh """
                    docker run --rm \\
                        --user root \\
                        -v "\$WORKSPACE":/workspace \\
                        -w /workspace \\
                        -e APP_ENV=ci \\
                        -e BUILD_DATE="${env.BUILD_DATE}" \\
                        -e GIT_COMMIT="${env.GIT_COMMIT}" \\
                        ${env.IMAGE_NAME}:${params.IMAGE_TAG} \\
                        sh -c 'pip install --no-cache-dir -q -r requirements-dev.txt
                               && mkdir -p reports
                               && pytest -q --maxfail=1
                                  --junitxml=reports/junit.xml
                                  --cov=app --cov-report=xml:reports/coverage.xml
                                  --cov-report=term-missing
                               && chmod -R a+rwX reports'
                """
                echo "Результаты тестов: reports/junit.xml, покрытие: reports/coverage.xml"
            }
        }

        stage('Публикация образа') {
            when {
                expression { params.PUBLISH_IMAGE == true }
            }
            steps {
                withCredentials([
                    usernamePassword(
                        credentialsId: "${REGISTRY_CREDENTIALS_ID}",
                        usernameVariable: 'REGISTRY_USER',
                        passwordVariable: 'REGISTRY_PASSWORD'
                    )
                ]) {
                    sh '''
                        echo "$REGISTRY_PASSWORD" | docker login "$REGISTRY" --username "$REGISTRY_USER" --password-stdin
                        docker push "${FULL_IMAGE}"
                    '''
                }
                echo "Образ ${env.FULL_IMAGE} опубликован в registry"
            }
        }

        stage('Deploy staging') {
            steps {
                sh """
                    IMAGE_TAG=${params.IMAGE_TAG} \\
                    BUILD_DATE=${env.BUILD_DATE} \\
                    GIT_COMMIT=${env.GIT_COMMIT} \\
                    docker compose -f deploy/staging/docker-compose.yml up -d --force-recreate
                """
                echo "Staging развёрнут: ${env.STAGING_URL}"
            }
        }

        stage('Smoke test staging') {
            steps {
                sh """
                    curl --fail --silent --show-error \\
                         --retry 10 --retry-delay 3 --retry-connrefused \\
                         ${env.STAGING_URL}/health
                    echo
                    curl --fail --silent --show-error \\
                         --retry 10 --retry-delay 3 --retry-connrefused \\
                         ${env.STAGING_URL}/api/v1/version
                    echo
                """
            }
        }

        stage('Приёмочные тесты staging') {
            steps {
                sh """
                    docker run --rm -i \\
                        --network host \\
                        -e SMOKE_TARGET_URL=${env.STAGING_URL} \\
                        ${env.IMAGE_NAME}:${params.IMAGE_TAG} \\
                        python - <<'PY'
import json
import os
import urllib.request

base = os.environ["SMOKE_TARGET_URL"].rstrip("/")


def call(method, path, payload=None):
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    request = urllib.request.Request(
        base + path,
        data=data,
        method=method,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=10) as response:
        body = response.read().decode("utf-8")
        return response.status, (json.loads(body) if body else None)


status, health = call("GET", "/health")
assert status == 200 and health["status"] == "ok", health

status, task = call("POST", "/api/v1/tasks", {"title": "Приёмочный тест CI", "project_id": 1})
assert status == 201, status
task_id = task["id"]

status, fetched = call("GET", "/api/v1/tasks/" + str(task_id))
assert status == 200 and fetched["title"] == "Приёмочный тест CI", fetched

status, updated = call("PUT", "/api/v1/tasks/" + str(task_id), {"status": "done"})
assert status == 200 and updated["status"] == "done", updated

status, _ = call("DELETE", "/api/v1/tasks/" + str(task_id))
assert status == 200, status

print("Приёмочные тесты staging пройдены: health, create, read, update, delete")
PY
                """
            }
        }

        stage('Ручное подтверждение') {
            steps {
                script {
                    timeout(time: 15, unit: 'MINUTES') {
                        input(
                            message: "Развернуть образ ${env.FULL_IMAGE} в production?",
                            ok: 'Approve'
                        )
                    }
                }
            }
        }

        stage('Deploy production') {
            steps {
                sh """
                    IMAGE_TAG=${params.IMAGE_TAG} \\
                    BUILD_DATE=${env.BUILD_DATE} \\
                    GIT_COMMIT=${env.GIT_COMMIT} \\
                    docker compose -f deploy/production/docker-compose.yml up -d --force-recreate
                """
                echo "Production развёрнут: ${env.PROD_URL}"
            }
        }

        stage('Smoke test production') {
            steps {
                sh """
                    curl --fail --silent --show-error \\
                         --retry 10 --retry-delay 3 --retry-connrefused \\
                         ${env.PROD_URL}/health
                    echo
                    curl --fail --silent --show-error \\
                         --retry 10 --retry-delay 3 --retry-connrefused \\
                         ${env.PROD_URL}/api/v1/version
                    echo
                """
            }
        }

        stage('Очистка') {
            when { always() }
            steps {
                sh '''
                    docker compose -f deploy/staging/docker-compose.yml down --remove-orphans || true
                    docker compose -f deploy/production/docker-compose.yml down --remove-orphans || true
                '''
            }
        }
    }

    post {
        always {
            junit allowEmptyResults: true, testResults: 'reports/junit.xml'
            archiveArtifacts artifacts: 'reports/**', allowEmptyArchive: true, fingerprint: true
            sh 'docker system prune -f || true'
            echo "Пайплайн завершён. Результат: ${currentBuild.currentResult}"
        }
        success {
            echo "Успех: TaskFlow API ${env.APP_VERSION} (${env.GIT_COMMIT}) развёрнут в staging и production"
        }
        failure {
            echo "Ошибка пайплайна. Смотрите лог стадии и артефакты reports/."
        }
        unstable {
            echo "Сборка нестабильна: часть проверок завершилась с предупреждениями."
        }
        cleanup {
            deleteDir()
        }
    }
}
