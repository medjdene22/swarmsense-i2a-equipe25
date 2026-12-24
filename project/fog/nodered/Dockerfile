FROM nodered/node-red:4.0.9
USER root
# Palette packages the flow needs (dashboard widgets + sqlite node).
# Installed into the image's /data so a fresh named volume inherits them.
RUN --mount=type=cache,target=/root/.npm npm install --prefix /data node-red-dashboard node-red-node-sqlite

COPY swarmsense_flow.json /opt/swarmsense_flow.json
COPY flows_cred_template.json /opt/flows_cred_template.json
COPY render.js entrypoint.sh /opt/
RUN chmod +x /opt/entrypoint.sh && mkdir -p /data && chown -R node-red:node-red /data /opt

USER node-red
ENTRYPOINT ["/opt/entrypoint.sh"]
