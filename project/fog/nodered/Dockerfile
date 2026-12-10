FROM nodered/node-red:latest

USER root
# Palette packages the flow needs (dashboard widgets + sqlite node).
# Installed into the image's /data so a fresh named volume inherits them.
RUN npm install --prefix /data node-red-dashboard node-red-node-sqlite

COPY swarmsense_flow.json /opt/swarmsense_flow.json
COPY settings.js /opt/settings.js
COPY flows_cred_template.json /opt/flows_cred_template.json
COPY entrypoint.sh /opt/entrypoint.sh
RUN chmod +x /opt/entrypoint.sh && mkdir -p /data && chown -R node-red:node-red /data /opt

USER node-red
ENTRYPOINT ["/opt/entrypoint.sh"]
