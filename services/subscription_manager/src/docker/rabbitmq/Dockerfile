FROM rabbitmq:3.8-management@sha256:4206c16c09a58d0a604668e91227c32f4a222368e796bfb7bf2e0d0d160ef97a

RUN rabbitmq-plugins enable --offline rabbitmq_mqtt rabbitmq_amqp1_0 rabbitmq_auth_mechanism_ssl

COPY rabbitmq.conf /etc/rabbitmq/rabbitmq.conf
