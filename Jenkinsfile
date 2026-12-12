pipeline {
    agent any

    triggers {
        pollSCM('* * * * *')
    }

    environment {
        IMAGE_NAME = 'iot-monitoring-dashboard'
        CONTAINER_NAME = 'iot-monitoring-dashboard'
        APP_PORT = '5000'
        MQTT_HOST = '192.168.232.253'
        MQTT_PORT = '1883'
    }

    stages {
        stage('Checkout') {
            steps {
                checkout scm
            }
        }

        stage('Validate Python Syntax') {
            steps {
                sh '''
                    docker run --rm -v "$PWD:/workspace" -w /workspace python:3.12-slim \
                        python -m py_compile app.py mqtt_client.py test_app.py agent.py inspect_mqtt.py
                '''
            }
        }

        stage('Automated Tests') {
            steps {
                sh '''
                    docker run --rm -v "$PWD:/workspace" -w /workspace python:3.12-slim \
                        sh -c "pip install --no-cache-dir -q Flask paho-mqtt pytest && pytest -v"
                '''
            }
        }

        stage('Build Docker Image') {
            steps {
                sh 'docker build -t ${IMAGE_NAME}:latest .'
            }
        }

        stage('Deploy Application') {
            steps {
                sh '''
                    docker rm -f ${CONTAINER_NAME} || true
                    docker run -d --name ${CONTAINER_NAME} --restart unless-stopped \
                        -p ${APP_PORT}:5000 \
                        -e MQTT_HOST=${MQTT_HOST} \
                        -e MQTT_PORT=${MQTT_PORT} \
                        ${IMAGE_NAME}:latest
                '''
            }
        }

        stage('Verify Application') {
            steps {
                sh '''
                    sleep 3
                    docker run --rm --network host python:3.12-slim \
                        python -c "import urllib.request; r1=urllib.request.urlopen('http://127.0.0.1:${APP_PORT}/'); r2=urllib.request.urlopen('http://127.0.0.1:${APP_PORT}/api/sensors'); assert r1.status == 200 and r2.status == 200; print('VERIFY OK:', r1.status, r2.status)"
                '''
            }
        }
    }

    post {
        always {
            sh 'docker ps --filter name=${CONTAINER_NAME}'
        }
    }
}
