FROM python@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
RUN apt-get update \
    && apt-get install --yes --no-install-recommends openjdk-21-jre-headless \
    && rm -rf /var/lib/apt/lists/* \
    && python -m pip install --no-cache-dir pyspark==4.0.3
COPY cell.py /opt/studio/cell.py
USER 65534:65534
ENTRYPOINT ["python", "-IBu", "/opt/studio/cell.py"]
