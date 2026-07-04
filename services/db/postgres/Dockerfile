FROM postgres:11@sha256:5d2aa4a7b5f9bdadeddcf87cf7f90a176737a02a30d917de4ab2e6a329bd2d45

ENV DB_NAME='smdb'

COPY ./services/db/postgres/data/postgresql.conf /etc/postgresql.conf

RUN mkdir /var/lib/postgresql/secrets/

COPY ./secrets/postgres/* /var/lib/postgresql/secrets/

RUN chmod 600 /var/lib/postgresql/secrets/server_key.pem

RUN chown -R postgres:postgres /var/lib/postgresql/secrets/

USER postgres
