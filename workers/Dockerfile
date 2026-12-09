FROM raga-runtime AS worker
USER 10001:10001
CMD ["celery", "-A", "workers.entrypoint:app", "worker", "--pool=prefork", "--concurrency=1", "--hostname=worker@%h", "--loglevel=INFO"]
