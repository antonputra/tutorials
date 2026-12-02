# PgBouncer, the connection pooler. The PgBouncer project publishes no image of its own and points to the
# distributions' packages, so the lab builds this one: the package from the PostgreSQL project's own repository
# (apt.postgresql.org), which the postgres image already has set up. psql comes with the base image.
FROM postgres:19.0
ARG PGBOUNCER=1.26.1-1.pgdg13+1
RUN apt-get update \
 && apt-get install -y --no-install-recommends pgbouncer=${PGBOUNCER} \
 && rm -rf /var/lib/apt/lists/*
COPY pgbouncer.ini userlist.txt /etc/pgbouncer/
USER postgres
EXPOSE 6432
ENTRYPOINT []
CMD ["pgbouncer", "/etc/pgbouncer/pgbouncer.ini"]
