import os

import boto3
from botocore.exceptions import ClientError


def main() -> None:
    bucket = os.environ["S3_BUCKET_NAME"]
    region = os.environ["AWS_REGION"]
    client = boto3.client(
        "s3",
        region_name=region,
        endpoint_url=os.environ["S3_ENDPOINT_URL"],
    )
    try:
        client.head_bucket(Bucket=bucket)
    except ClientError:
        client.create_bucket(
            Bucket=bucket,
            CreateBucketConfiguration={"LocationConstraint": region},
        )
    print(f"local S3 bucket ready: {bucket}")


if __name__ == "__main__":
    main()
