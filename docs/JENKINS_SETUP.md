# Настройка Jenkins для TaskFlow API

Пошаговая инструкция: от чистой машины до первого успешного пайплайна.
Все примеры рассчитаны на учебный стенд (Linux + Docker), но шаги те же и для
Windows-хоста с Docker Desktop: меняются только команды запуска контейнеров.

---

## 1. Предварительные требования

| Компонент | Версия / минимум | Зачем |
|-----------|------------------|-------|
| Docker Engine | 24+ | запуск Jenkins и docker-агента |
| docker compose | v2 | деплой staging/production |
| Git | 2.30+ | получение исходников из SCM |
| RAM | 4 ГБ | Jenkins + два контейнера приложения |
| Свободный порт | 8090 | веб-интерфейс Jenkins (8080/8081 заняты окружениями) |

Проверка:

```bash
docker --version
docker compose version
git --version
```

---

## 2. Установка Jenkins

### 2.1. Контейнер с Jenkins

```bash
docker volume create jenkins_home

docker run -d --name jenkins \
  --restart unless-stopped \
  -p 8090:8080 -p 50000:50000 \
  -v jenkins_home:/var/jenkins_home \
  -v /var/run/docker.sock:/var/run/docker.sock \
  jenkins/jenkins:lts-jdk17
```

Флаг `-v /var/run/docker.sock:/var/run/docker.sock` даёт Jenkins доступ к Docker
хоста — это простейший способ выполнять `docker build` в учебной среде.
В production так делать не рекомендуется: используйте отдельного docker-агента.

### 2.2. Первоначальная разблокировка

```bash
docker exec jenkins cat /var/jenkins_home/secrets/initialAdminPassword
```

1. Откройте <http://localhost:8090>.
2. Вставьте пароль из команды выше.
3. Выберите **Install suggested plugins** — базовый набор уже включает Pipeline и Git.
4. Создайте администратора и сохраните URL Jenkins (например, `http://localhost:8090/`).

---

## 3. Плагины

**Manage Jenkins → Plugins → Available plugins**, установить:

| Плагин | Назначение |
|--------|------------|
| **Pipeline** (Workflow) | декларативный синтаксис `Jenkinsfile` |
| **Git** | работа с Git-репозиториями и webhook |
| **Docker Pipeline** | шаги `docker.build`, `docker.withRegistry` (в нашем Jenkinsfile используется `sh docker`, но плагин полезен) |
| **JUnit** | публикация отчёта `reports/junit.xml` |
| **Blue Ocean** | наглядное представление стадий |
| **Credentials Binding** | `withCredentials` для docker-registry и github-token |
| **Email Extension** | уведомления о результате сборки |
| **Timestamper** | метки времени в консоли (используется `timestamps()`) |
| **AnsiColor** | цветной вывод (используется `ansiColor('xterm')`) |

После установки перезапустить Jenkins (**Restart Jenkins when installation is
complete and no jobs are running**).

Проверка через CLI (необязательно):

```bash
docker exec jenkins jenkins-plugin-cli --list
```

---

## 4. Credentials

**Manage Jenkins → Credentials → System → Global credentials (unrestricted) →
Add Credentials.**

### 4.1. `docker-registry`

- **Kind:** Username with password
- **ID:** `docker-registry` (именно этот ID указан в `Jenkinsfile` в переменной
  `REGISTRY_CREDENTIALS_ID`)
- **Username:** логин в registry (например, `jenkins-pusher`)
- **Password:** токен/пароль registry
- **Description:** «Доступ к Docker registry для публикации образа TaskFlow API»

### 4.2. `github-token`

- **Kind:** Secret text
- **ID:** `github-token`
- **Secret:** personal access token GitHub (scope `repo`, для webhook достаточно
  прав на чтение)
- **Description:** «Токен GitHub для checkout и webhook»

> В репозитории нет и не должно быть реальных секретов. `Jenkinsfile` обращается
> к ним только через `withCredentials`, значения в лог не попадают
> (Jenkins маскирует их как `****`).

---

## 5. Агент с меткой `docker`

Пайплайн объявляет `agent { label 'docker' }`, поэтому у Jenkins должен быть
узел с этой меткой.

### Вариант A. Встроенный узел (проще всего для лабораторной)

1. **Manage Jenkins → Nodes → Built-In Node → Configure**.
2. В поле **Labels** добавьте `docker`.
3. Убедитесь, что внутри контейнера Jenkins доступны `docker`, `docker compose`,
   `git`, `curl` (образ `jenkins/jenkins:lts-jdk17` их не содержит — установите
   пакеты или используйте вариант B).

### Вариант B. Отдельный агент (рекомендуется)

1. **Manage Jenkins → Nodes → New Node**.
2. Имя: `docker-agent-1`, тип **Permanent Agent**.
3. **Remote root directory:** `/home/jenkins/agent`.
4. **Labels:** `docker`.
5. **Launch method:** `Launch agents via SSH`.
6. **Host:** адрес машины с Docker; **Credentials:** SSH-ключ агента.
7. **Host Key Verification Strategy:** `Non verifying Verification Strategy`
   (для стенда).
8. Сохранить и запустить агента (иконка «Launch agent»).

На агенте предварительно установить:

```bash
sudo apt-get update && sudo apt-get install -y docker.io docker-compose-plugin git curl
sudo usermod -aG docker jenkins
```

Проверка на агенте:

```bash
docker run --rm hello-world
docker compose version
```

### Вариант C. Docker-агент в самом пайплайне

Если хочется изолировать инструменты, можно заменить `agent { label 'docker' }`
на:

```groovy
agent {
    docker {
        image 'docker:27-cli'
        args '-v /var/run/docker.sock:/var/run/docker.sock'
    }
}
```

Но тогда внутри контейнера нет `git`/`curl`, и потребуется доустановка пакетов.
Для ПР4 достаточно варианта A или B.

---

## 6. Создание Pipeline job из SCM

1. **New Item → Pipeline → имя `taskflow-api-ci` → OK**.
2. Раздел **General**:
   - включить **GitHub project**, указать URL репозитория;
   - включить **This project is parameterized** — параметры подхватятся из
     `Jenkinsfile`, но их можно продублировать вручную (см. п. 8);
   - **Do not allow concurrent builds** (в пайплайне уже есть
     `disableConcurrentBuilds()`).
3. Раздел **Build Triggers**:
   - **GitHub hook trigger for GITScm polling**;
   - при необходимости **Poll SCM** с расписанием `H/5 * * * *`.
4. Раздел **Pipeline**:
   - **Definition:** `Pipeline script from SCM`;
   - **SCM:** `Git`;
   - **Repository URL:** `https://github.com/<user>/taskflow-api.git`
     (или локальный путь/ssh-URL стенда);
   - **Credentials:** `github-token` (если репозиторий приватный);
   - **Branch Specifier:** `*/main`;
   - **Script Path:** `Jenkinsfile` (для базового варианта — `Jenkinsfile.basic`).
5. **Save**.

Первый запуск: **Build Now**. Если всё настроено верно, стадии появятся в
**Blue Ocean** или в логе сборки.

> Быстрая проверка синтаксиса без запуска сборки:
> **Manage Jenkins → Script Console** не подходит; используйте
> `Pipeline Syntax → Declarative Directive Generator` либо плагин
> **Pipeline Linter** (`POST /pipeline-model-converter/validate`).

---

## 7. Webhook GitHub

1. Настройте публичный адрес Jenkins: **Manage Jenkins → System → Jenkins URL**,
   например `https://jenkins.example.com/`.
2. В GitHub: **Repository → Settings → Webhooks → Add webhook**.
   - **Payload URL:** `http://<jenkins-host>:8090/github-webhook/`
     (обязательно со слэшем на конце);
   - **Content type:** `application/json`;
   - **Which events:** `Just the push event`;
   - **Active:** включено.
3. Проверка: **Recent Deliveries** — доставка должна вернуть `200`.

Для локального Jenkins удобно использовать туннель:

```bash
ngrok http 8090
# Payload URL: https://<random>.ngrok-free.app/github-webhook/
```

Если webhook недоступен (закрытая сеть), оставьте **Poll SCM** — Jenkins будет
сам опрашивать репозиторий.

---

## 8. Параметры сборки

Параметры объявлены в `Jenkinsfile` и появляются автоматически после первого
запуска (кнопка **Build with Parameters**):

| Параметр | Тип | Значения / по умолчанию | Смысл |
|----------|-----|--------------------------|-------|
| `BRANCH` | choice | `main`, `develop`, `release/1.4` | ветка сборки |
| `IMAGE_TAG` | choice | `latest`, `staging`, `1.4.0` | тег образа |
| `PUBLISH_IMAGE` | boolean | `false` | публиковать ли образ в registry |
| `REGISTRY` | string | `registry.example.com/taskflow` | адрес registry |

> `BRANCH` — информационный параметр: стадия Checkout использует `checkout scm`,
> поэтому фактическую ветку задаёт **Branch Specifier** в настройках job.
> Параметр удобен для ручного запуска и попадает в описание сборки.

Рекомендуемые комбинации:

- проверка pull request — `IMAGE_TAG=latest`, `PUBLISH_IMAGE=false`;
- ночная сборка — `IMAGE_TAG=staging`, `PUBLISH_IMAGE=true`;
- релиз — `IMAGE_TAG=1.4.0`, `PUBLISH_IMAGE=true`, затем ручное подтверждение
  и деплой в production.

---

## 9. Уведомления (Email Extension)

1. **Manage Jenkins → System → Extended E-mail Notification**:
   - SMTP server: `smtp.example.com`, порт `587`;
   - **Use TLS**, credentials для SMTP.
2. **Default Subject:** `$PROJECT_NAME — $BUILD_NUMBER — $BUILD_STATUS`.
3. В `Jenkinsfile` добавить в `post`:

```groovy
post {
    failure {
        emailext(
            to: 'team@example.com',
            subject: "Сборка TaskFlow API #${env.BUILD_NUMBER} упала",
            body: "Проверьте лог: ${env.BUILD_URL}console",
            attachLog: true
        )
    }
}
```

Для ПР4 уведомления опциональны: в основном `Jenkinsfile` используются
сообщения `echo` в лог, чтобы не требовать настроенного SMTP.

---

## 10. Типовые проблемы

| Симптом | Причина | Решение |
|---------|---------|---------|
| `No agent found with label docker` | у узла нет метки | добавить метку `docker` (п. 5) |
| `docker: command not found` | Docker не установлен на агенте | установить Docker / смонтировать `docker.sock` |
| `permission denied while trying to connect to the Docker daemon` | пользователь jenkins не в группе docker | `usermod -aG docker jenkins` + перелогин |
| `docker compose` не найден | установлен старый `docker-compose` | установить `docker-compose-plugin` |
| Публикация падает на `docker login` | неверный ID credentials или registry | проверить `REGISTRY_CREDENTIALS_ID` и `REGISTRY` |
| `junit` не находит отчёт | тесты не выполнились | смотреть стадию Unit tests; отчёт `reports/junit.xml` |
| Порт 8080/8081 занят | запущены другие окружения | `docker compose down`, сменить порты |
| Сборка «висит» на ручном подтверждении | никто не нажал Approve | 15-минутный таймаут отменит стадию |
| Webhook не срабатывает | неверный Payload URL / нет доступа | проверить `/github-webhook/`, использовать ngrok или Poll SCM |

---

## 11. Проверка после настройки

```bash
# 1. Jenkins отвечает
curl -I http://localhost:8090/login

# 2. Агент с меткой docker онлайн
#    Manage Jenkins → Nodes: узел должен быть «зелёным»

# 3. Сборка запускается и проходит стадии
#    Build with Parameters: IMAGE_TAG=latest, PUBLISH_IMAGE=false

# 4. Окружения подняты и отвечают
curl http://localhost:8081/health   # staging
curl http://localhost:8080/health   # production (после Approve)
```

Итог: push в `main` → webhook → сборка → тесты → деплой staging → ручное
подтверждение → production. Схема стадий и обработка ошибок описаны в
[PIPELINE.md](PIPELINE.md).
