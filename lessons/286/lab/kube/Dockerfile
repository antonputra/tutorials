# The lab's Kubernetes tools in one image, so nothing but Docker has to be installed:
# kind makes a cluster out of containers, kubectl talks to it, git and the Docker client serve the pipeline.
FROM docker:29-cli
ARG TARGETARCH
ARG KIND=v0.33.0
ARG KUBECTL=v1.37.0
RUN apk add --no-cache bash curl git \
 && curl -fsSLo /usr/local/bin/kind "https://kind.sigs.k8s.io/dl/${KIND}/kind-linux-${TARGETARCH}" \
 && echo "$(curl -fsSL "https://github.com/kubernetes-sigs/kind/releases/download/${KIND}/kind-linux-${TARGETARCH}.sha256sum" | cut -d' ' -f1)  /usr/local/bin/kind" | sha256sum -c - \
 && curl -fsSLo /usr/local/bin/kubectl "https://dl.k8s.io/release/${KUBECTL}/bin/linux/${TARGETARCH}/kubectl" \
 && echo "$(curl -fsSL "https://dl.k8s.io/release/${KUBECTL}/bin/linux/${TARGETARCH}/kubectl.sha256")  /usr/local/bin/kubectl" | sha256sum -c - \
 && chmod +x /usr/local/bin/kind /usr/local/bin/kubectl
ENV KUBECONFIG=/kube/config
WORKDIR /lab
