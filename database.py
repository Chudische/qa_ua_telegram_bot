
import os
import boto3
from boto3.dynamodb.conditions import Key
from datetime import datetime, timedelta

DYNAMODB_TABLE_NAME = os.getenv("DYNAMODB_TABLE_NAME", "qaua-telebot-members")

if os.getenv("AWS_SAM_LOCAL"):
    # For local testing with SAM, connect to the DynamoDB container by its name
    dynamodb = boto3.resource("dynamodb", endpoint_url="http://dynamodb-local:8000")
else:
    # In the cloud, boto3 will automatically find the correct endpoint
    dynamodb = boto3.resource("dynamodb")

print(f"--- In Lambda, trying to use table name: {DYNAMODB_TABLE_NAME} ---")
table = dynamodb.Table(DYNAMODB_TABLE_NAME)


def add_new_member(user_id: int, full_name: str, username: str):
    """Adds a new member to the database with status 'NEW'."""
    print(f"Adding new member: {user_id} - {full_name}")
    table.put_item(
        Item={
            "user_id": user_id,
            "full_name": full_name,
            "username": username,
            "join_timestamp": int(datetime.now().timestamp()),
            "status": "NEW",  # Status can be: NEW, ACTIVE, NOTIFIED, KICK_LIST
        }
    )


def update_member_status(user_id: int, new_status: str):
    """Updates the status of a member."""
    print(f"Updating status for {user_id} to {new_status}")
    table.update_item(
        Key={"user_id": user_id},
        UpdateExpression="set #s = :s",
        ExpressionAttributeNames={"#s": "status"},
        ExpressionAttributeValues={":s": new_status},
    )


def get_member(user_id: int):
    """Retrieves a single member from the database."""
    response = table.get_item(Key={"user_id": user_id})
    return response.get("Item")


def get_members_by_status(status: str):
    """Scans the table to get all members with a specific status."""
    # Note: A scan is less efficient than a query, but for a small table (<1MB)
    # and infrequent execution (once a day), it's acceptable.
    # For larger scale, a Global Secondary Index on the 'status' attribute would be better.
    response = table.scan(FilterExpression="#s = :s",
                          ExpressionAttributeNames={"#s": "status"},
                          ExpressionAttributeValues={":s": status})
    return response.get("Items", [])


def get_new_members_for_notification():
    """Gets members who joined >= 2 days ago and have NEW status."""
    two_days_ago_ts = int((datetime.now() - timedelta(days=2)).timestamp())
    response = table.scan(
        FilterExpression="#s = :status AND join_timestamp <= :ts",
        ExpressionAttributeNames={"#s": "status"},
        ExpressionAttributeValues={":status": "NEW", ":ts": two_days_ago_ts}
    )
    return response.get("Items", [])


def get_notified_members_for_kick():
    """Gets members who were notified >= 1 day ago (i.e., joined >= 3 days ago)."""
    three_days_ago_ts = int((datetime.now() - timedelta(days=3)).timestamp())
    response = table.scan(
        FilterExpression="#s = :status AND join_timestamp <= :ts",
        ExpressionAttributeNames={"#s": "status"},
        ExpressionAttributeValues={":status": "NOTIFIED", ":ts": three_days_ago_ts}
    )
    return response.get("Items", [])


def delete_member(user_id: int):
    """Deletes a member from the database."""
    print(f"Deleting member: {user_id}")
    table.delete_item(Key={"user_id": user_id})


def clear_members_by_status(status: str):
    """Deletes all members with a given status."""
    members_to_delete = get_members_by_status(status)
    if not members_to_delete:
        return 0
    
    with table.batch_writer() as batch:
        for member in members_to_delete:
            batch.delete_item(Key={"user_id": member["user_id"]})
    return len(members_to_delete)

