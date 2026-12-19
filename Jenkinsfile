pipeline{
    agent any
    stages{
        stage("Get code"){
            steps{
                git branch: 'main', url:'https://github.com/lastnamefirstname2027-byte/classgame.git'
            }
        }
        stage("Build docker image"){
            steps{
                sh "docker build -t voidlevi/game:${BUILD_NUMBER} ."
            }
        }
        
        stage('Login to Docker Hub') {
            steps {
                script {
                    withCredentials([usernamePassword(credentialsId: 'docker_cred', passwordVariable: 'DOCKER_PASS', usernameVariable: 'DOCKER_USER')]) {
                        sh ''' echo ${DOCKER_PASS} | docker login -u ${DOCKER_USER} --password-stdin '''
                    }
                } 
            }   
        }
        
        stage("Push image to docker hub"){
            steps{
                sh "docker push voidlevi/game:${BUILD_NUMBER}"
            }
        }
        
        stage("Update Deployment"){
            steps{
                sh 'kubectl set image deployment game1 game=voidlevi/game:${BUILD_NUMBER}'
            }
        }
    }
}
