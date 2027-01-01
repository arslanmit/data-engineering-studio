# Everything that a run needs beside the cluster: Terraform, its Kubernetes provider and Python. A run itself has no network.
FROM hashicorp/terraform:1.17.3@sha256:6d6999dfef9c3b8c2e2b34bd13cd8c5f856b17565933d505c62add4893891a0f AS terraform
COPY versions.tf .terraform.lock.hcl /build/
# init checks the provider against the lock file. The folder that it fills has the layout of a mirror.
RUN terraform -chdir=/build init -input=false -no-color && mv /build/.terraform/providers /mirror

FROM python@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
COPY --from=terraform /bin/terraform /usr/local/bin/terraform
COPY --from=terraform /mirror /mirror
COPY terraform.rc /etc/terraform.rc
ENV TF_CLI_CONFIG_FILE=/etc/terraform.rc TF_IN_AUTOMATION=1 TF_INPUT=0
