// SwarmSense Node-RED settings (written to /data/settings.js at container start).
// credentialSecret:false disables credential encryption so flows_cred.json can be
// generated from the environment by entrypoint.sh (config-as-code, no secret in git).
// Local-simulation only: anyone with access to the /data volume can read the
// (dev-default) broker password. Set a real credentialSecret + strong passwords
// before exposing this stack anywhere.
module.exports = {
    credentialSecret: false,
    flowFile: 'flows.json',
    ui: { path: 'ui' },
    editorTheme: { projects: { enabled: false } }
};
