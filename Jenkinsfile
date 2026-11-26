
def scannerCmd(String dockerOpts, String image, String args) {
    return "docker run --rm --volumes-from ${env.JENKINS_CONTAINER} -w '${env.WORKSPACE}' " +
           "-e GIT_CONFIG_COUNT=1 -e GIT_CONFIG_KEY_0=safe.directory -e 'GIT_CONFIG_VALUE_0=*' " +
           "${dockerOpts} ${image} ${args}"
}


def gate(String tool, String cmd, int findingsRc) {
    int rc = sh(script: cmd, returnStatus: true)
    if (rc == 0) {
        echo "OK: ${tool} - проблем не найдено"
        return
    }
    if (rc == findingsRc) {
        if (env.SECURITY_GATE == 'true') {
            error("${tool}: найдены проблемы безопасности - релиз остановлен. Подробности выше и в reports/")
        }
        unstable("${tool}: найдены проблемы (SECURITY_GATE=false - сборка не останавливается)")
        return
    }
    error("${tool}: сбой запуска инструмента (код ${rc}). Это не результат проверки - смотрите лог выше")
}

def report(String cmd) {
    sh(script: "${cmd} || true")
}

pipeline {
    agent any

    options {
        skipDefaultCheckout(false)
        disableConcurrentBuilds()
        timeout(time: 45, unit: 'MINUTES') 
    }

    environment {

        JENKINS_CONTAINER = 'jenkins'


        SECURITY_GATE = 'false'

        TRIVY_SEVERITY        = 'HIGH,CRITICAL'
        TRIVY_IGNORE_UNFIXED  = '--ignore-unfixed'


        TRIVY_IMAGE    = 'aquasec/trivy:0.75.0'
        SEMGREP_IMAGE  = 'semgrep/semgrep:1.180.0'
        GITLEAKS_IMAGE = 'zricethezav/gitleaks:v8.30.1'
        HADOLINT_IMAGE = 'hadolint/hadolint:v2.15.1'

        TRIVY_OPTS = '-v trivy-cache:/root/.cache/trivy'
    }

    stages {

        stage('Checkout') {
            steps {
                checkout scm

                sh 'rm -rf reports || true; mkdir -p reports; chmod 777 reports'
            }
        }

        stage('Test') {
            steps {
                sh """
                    docker run --rm --volumes-from jenkins -w ${WORKSPACE} python:3.12-slim \\
                        bash -c "pip install --no-cache-dir -r requirements.txt pytest httpx && python -m pytest tests/ -v"
                """
            }
        }

        stage('Determine next version') {
            steps {
                script {
                    sh 'chmod +x scripts/bump_version.sh'
                    env.NEW_VERSION = sh(
                        script: "bash scripts/bump_version.sh | tail -n1",
                        returnStdout: true
                    ).trim()
                    echo "Новая версия калькулятора: ${env.NEW_VERSION}"
                }
            }
        }

        stage('Security: source') {
            parallel {

                stage('Semgrep (SAST)') {
                    steps {
                        script {
                            gate('Semgrep', scannerCmd('', env.SEMGREP_IMAGE,
                                'semgrep scan --metrics=off --disable-version-check ' +
                                '--config p/python --config p/dockerfile ' +
                                '--severity WARNING --severity ERROR --error ' +
                                '--exclude reports --exclude .venv ' +
                                '--json-output=reports/semgrep.json .'), 1)
                        }
                    }
                }

                stage('Gitleaks (secrets)') {
                    steps {
                        script {
                            gate('Gitleaks', scannerCmd('', env.GITLEAKS_IMAGE,
                                'git --no-banner --redact --exit-code 10 --log-opts=HEAD ' +
                                '--report-format json --report-path reports/gitleaks.json .'), 10)
                        }
                    }
                }

                stage('Hadolint (Dockerfile)') {
                    steps {
                        script {

                            String hl = "docker run --rm -i --entrypoint /bin/hadolint ${env.HADOLINT_IMAGE}"
                            report("${hl} --no-fail --format json - < Dockerfile > reports/hadolint.json")
                            gate('Hadolint', "${hl} --failure-threshold warning --format tty - < Dockerfile", 1)
                        }
                    }
                }

                stage('Trivy fs (dependencies)') {
                    steps {
                        script {
                            String common = "fs --scanners vuln,secret,misconfig --severity ${env.TRIVY_SEVERITY} " +
                                            "${env.TRIVY_IGNORE_UNFIXED} --skip-dirs .git --skip-dirs reports"
                            report(scannerCmd(env.TRIVY_OPTS, env.TRIVY_IMAGE,
                                "${common} --format json --output reports/trivy-fs.json ."))
                            gate('Trivy fs', scannerCmd(env.TRIVY_OPTS, env.TRIVY_IMAGE,
                                "${common} --format table --exit-code 10 ."), 10)
                        }
                    }
                }
            }
        }

        stage('Build image') {
            steps {
                sh """
                    docker build --pull --build-arg APP_VERSION=${NEW_VERSION} \\
                        -t calculator-api-demo:${NEW_VERSION} \\
                        -t calculator-api-demo:latest .
                """
            }
        }


        stage('Security: image') {
            steps {
                script {
                    String common = "image --image-src docker --scanners vuln,secret --severity ${env.TRIVY_SEVERITY} " +
                                    "${env.TRIVY_IGNORE_UNFIXED}"
                    report(scannerCmd(env.TRIVY_OPTS, env.TRIVY_IMAGE,
                        "${common} --format json --output reports/trivy-image.json calculator-api-demo:${env.NEW_VERSION}"))
                    gate('Trivy image', scannerCmd(env.TRIVY_OPTS, env.TRIVY_IMAGE,
                        "${common} --format table --exit-code 10 calculator-api-demo:${env.NEW_VERSION}"), 10)
                }
            }
        }
    }

    post {
        always {

            archiveArtifacts artifacts: 'reports/**', allowEmptyArchive: true
        }
        success {
            echo "Пайплайн завершён успешно. Версия: ${env.NEW_VERSION ?: 'н/д'}. Локальный образ: calculator-api-demo:${env.NEW_VERSION ?: 'latest'}"
        }
        unstable {
            echo "Сборка UNSTABLE: сканеры нашли проблемы, но SECURITY_GATE=false. Смотрите отчёты в reports/."
        }
        failure {
            echo "Пайплайн завершился с ошибкой - версия НЕ обновлена (тег не создан). Причина указана в логе выше / в отчётах reports/."
        }
    }
}


// позже если появится реестр образов или сервер для деплоя, нужно добавить
// такие стадии после 'Build image' (нужны доп. credentials
// "docker-registry-creds" и "deploy-ssh-key"):
//
// stage('Push image') {
//     steps {
//         withCredentials([usernamePassword(credentialsId: 'docker-registry-creds',
//                                            usernameVariable: 'REG_USER',
//                                            passwordVariable: 'REG_PASS')]) {
//             sh """
//                 echo "\$REG_PASS" | docker login -u "\$REG_USER" --password-stdin
//                 docker tag calculator-api-demo:${NEW_VERSION} <ваш_логин>/calculator-api-demo:${NEW_VERSION}
//                 docker push <ваш_логин>/calculator-api-demo:${NEW_VERSION}
//             """
//         }
//     }
// }
//
// stage('Deploy') {
//     steps {
//         sshagent(credentials: ['deploy-ssh-key']) {
//             sh "ssh user@server 'docker pull ... && docker run ...'"
//         }
//     }
// }
