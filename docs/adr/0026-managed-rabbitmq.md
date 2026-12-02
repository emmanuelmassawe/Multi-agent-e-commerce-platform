# 0026. Managed RabbitMQ broker on AWS

- Status: accepted
- Date: 2026-12-02

## Context

Celery uses RabbitMQ for durable asynchronous jobs. The current Compose broker is not an AWS deployment design.

## Decision drivers

Private access, TLS, failure recovery, queue durability, maintenance effort and operations visibility.

## Options considered

1. Amazon MQ for RabbitMQ: managed broker, single instance for development and a three-AZ cluster for production.
2. Self-run RabbitMQ on EC2 or ECS: more control, with broker patching, clustering and backup operations owned by CLOS.

## Evidence

AWS documents [single-instance and three-AZ cluster deployments](https://docs.aws.amazon.com/amazon-mq/latest/developer-guide/rabbitmq-broker-architecture.html) and [TLS client connections](https://docs.aws.amazon.com/amazon-mq/latest/developer-guide/data-protection.html). A production queue benchmark and AWS cost comparison are **not measured yet**.

## Decision

Use a private Amazon MQ RabbitMQ broker. Production requires cluster deployment across three AZs; development may use a single instance. Credentials must originate in Secrets Manager and clients must validate TLS.

## Consequences

The Celery broker URL changes to AMQPS and must be tested with the managed endpoint. Broker and worker alarms need real queue thresholds after staging measurement. No broker credentials belong in Terraform variables or state.
