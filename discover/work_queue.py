"""SQS transport for account-scoped collection requests."""
import json
from .telemetry import operation


class QueueUnavailable(Exception):
    pass


class WorkQueue:
    def __init__(self, url, client):
        self.url, self.client = url, client

    @classmethod
    def connect(cls, url):
        import boto3
        from botocore.config import Config
        return cls(url, boto3.client("sqs", config=Config(
            connect_timeout=3, read_timeout=25, retries={"total_max_attempts": 2},
        )))

    def enqueue(self, account, product):
        try:
            with operation("SQS send", 4) as header:
                attrs = {"traceparent": {"DataType": "String", "StringValue": header}} if header else {}
                self.client.send_message(QueueUrl=self.url, MessageAttributes=attrs, MessageBody=json.dumps(
                    {"version": 1, "account": account, "product": product},
                ))
        except Exception as error:
            raise QueueUnavailable("Could not enqueue collection") from error

    def receive(self):
        result = self.client.receive_message(QueueUrl=self.url, WaitTimeSeconds=20, MaxNumberOfMessages=1,
                                             MessageAttributeNames=["traceparent"])
        return next(iter(result.get("Messages", [])), None)

    def delete(self, receipt):
        self.client.delete_message(QueueUrl=self.url, ReceiptHandle=receipt)

    def extend(self, receipt):
        self.client.change_message_visibility(QueueUrl=self.url, ReceiptHandle=receipt, VisibilityTimeout=900)
