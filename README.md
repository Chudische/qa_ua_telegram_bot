# QA-UA Telegram Member Bot

This project is a serverless Telegram bot designed to manage new members in a chat group. Its primary function is to welcome new users, prompt them to introduce themselves, and manage a list of users who may be removed for not participating.

## Serverless Architecture

The bot is built to run entirely on AWS using a cost-effective and scalable serverless architecture:

- **AWS Lambda:** The core bot logic is split into two Lambda functions:
  1.  A main function that processes incoming updates from Telegram via a webhook.
  2.  A scheduled function that runs daily to handle notifications and reminders.
- **Amazon API Gateway:** Provides a public HTTP endpoint for the Telegram webhook to trigger the main Lambda function.
- **Amazon DynamoDB:** Used as a persistent, serverless database to store the state of new members (join date, status, etc.), replacing the need for in-memory tracking.
- **Amazon EventBridge:** A scheduled rule that triggers the notification Lambda function once per day.
- **AWS SAM (Serverless Application Model):** The entire infrastructure is defined as code in the `template.yaml` file, allowing for automated and repeatable deployments.

## Features

- Automatically welcomes new members with a customizable message.
- Tracks new members who have not yet sent a message.
- After 2 days, sends a public reminder tagging users who have not introduced themselves.
- After 3 days, moves inactive new users to a "kick list" for moderator review.
- Provides commands for chat administrators:
  - `/show_new_members`: Displays the list of new members being tracked.
  - `/show_kick_list`: Displays the list of members marked for removal.
  - `/clean_new_members_list`: Clears the new members list.
  - `/clean_kick_list`: Clears the kick list.

## Deployment to AWS

The application is designed to be deployed using the AWS SAM CLI.

**Prerequisites:**
- AWS CLI
- AWS SAM CLI
- Docker

**Steps:**

1.  **Store Secrets:** Before deploying, you must store your bot's token and chat ID in **AWS Systems Manager Parameter Store**. The `template.yaml` is configured to read them from there.
    - Create a `SecureString` parameter named `/qaua-telebot/token` for your bot token.
    - Create a `String` parameter named `/qaua-telebot/chat_id` for your target chat ID.

2.  **Build the Application:**
    ```bash
    sam build
    ```

3.  **Deploy the Application:**
    Follow the interactive deployment guide.
    ```bash
    sam deploy --guided
    ```

4.  **Set the Webhook:**
    After deployment, SAM will output the `ApiUrl`. Copy this URL and use it to set the webhook for your Telegram bot by visiting the following URL in your browser:
    `https://api.telegram.org/bot<YOUR_TOKEN>/setWebhook?url=<YOUR_API_GATEWAY_URL>`

## Local Testing

You can test the entire application on your local machine before deploying.

1.  **Create a Docker Network:**
    ```bash
    docker network create sam-local-network
    ```

2.  **Run DynamoDB Local:**
    ```bash
    docker run --rm --network sam-local-network --name dynamodb-local -p 8000:8000 -d amazon/dynamodb-local
    ```

3.  **Create the Local Table:**
    ```bash
    aws dynamodb create-table \
        --table-name qaua-telebot-members \
        --attribute-definitions AttributeName=user_id,AttributeType=N \
        --key-schema AttributeName=user_id,KeyType=HASH \
        --provisioned-throughput ReadCapacityUnits=1,WriteCapacityUnits=1 \
        --endpoint-url http://localhost:8000 \
        --region us-east-1
    ```

4.  **Build and Test:**
    Build the application, then start the local API.
    ```bash
    sam build
    sam local start-api --docker-network sam-local-network
    ```

5.  **Invoke the Function:**
    In a separate terminal, send a sample event using `curl` to test the main webhook handler.
    ```bash
    # See event.json for an example payload
    curl -X POST -H "Content-Type: application/json" -d @event.json http://127.0.0.1:3000/webhook
    ```

6.  **Test the Notification Function:**
    You can invoke the scheduled function directly:
    ```bash
    sam local invoke TelegramNotificationFunction
    ```
