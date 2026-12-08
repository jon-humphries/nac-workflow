// Generates the Meraki Workflows export for "Network as Code for Meraki - Create Site PR".
//
//   node meraki-workflow/tools/build_workflow.mjs meraki-workflow/Network_as_Code_for_Meraki_Create_Site_PR.json
//
// The workflow takes one input, Site Request (JSON written by an AI agent or a person), checks
// it has the required fields, and forwards it unchanged to GitHub as a repository_dispatch
// event. GitHub Actions in jon-humphries/nac-workflow then writes the NaC site file, runs
// nac-validate and opens a pull request; Terraform plans on the PR and applies on merge.
// The workflow never changes the Meraki network itself.
import fs from "node:fs";

const REPOSITORY = "jon-humphries/nac-workflow"; // change here to point at another repo
const EVENT_TYPE = "nac-site-request";

// Meraki Workflows validates every unique_name with a rule it does not document, so IDs are
// never invented: tools/ids.json holds IDs Meraki has already issued, keyed by object name.
const IDS = JSON.parse(fs.readFileSync(new URL("./ids.json", import.meta.url), "utf8"));
const used = new Set();
const id = (kind, key) => {
  const suffix = IDS[key];
  if (!suffix) throw new Error(`No Meraki-issued ID for "${key}" in tools/ids.json`);
  if (used.has(key)) throw new Error(`ID key used twice: ${key}`);
  used.add(key);
  return `${kind}_${suffix}`;
};

const WF = id("definition_workflow", "workflow");
const CAT = id("category", "category");
const T_GITHUB = id("definition_target", "target:GitHub API");

// ---- variables ----
const v = {};
function variable(key, name, scope, type, description, extra = {}) {
  const unique = id("variable_workflow", `var:${name}`);
  v[key] = `$workflow.${WF}.${scope}.${unique}$`;
  return {
    schema_id: type,
    properties: {
      value: type === "datatype.integer" ? 0 : "",
      scope, name, type, description,
      is_required: false,
      display_on_wizard: false,
      is_invisible: false,
      variable_string_format: scope === "input" && type === "datatype.string" ? "text" : "",
      ...extra,
    },
    unique_name: unique,
    object_type: "variable_workflow",
  };
}
const variables = [
  variable("request", "Site Request", "input", "datatype.string",
    'JSON object: {"site": "leeds-01", "intent": "free text", "yaml": "<Network as Code site file>", "requested_by": "...", "request_id": "unique-id"}. Forwarded unchanged to GitHub; the repository validates it.',
    { is_required: true }),
  variable("githubToken", "GitHub Token", "local", "datatype.secure_string",
    `Fine-grained GitHub token for ${REPOSITORY} only, permission Contents: read and write (needed to send repository_dispatch).`),
  variable("result", "Result", "output", "datatype.string", "Dispatched or Failure."),
  variable("statusCode", "Status Code", "output", "datatype.integer", "HTTP status from GitHub (204 when dispatched), or 400 for an incomplete request."),
  variable("statusMessage", "Status Message", "output", "datatype.string", "Where to find the pull request and the GitHub Actions run."),
  variable("errorMessage", "Error Message", "output", "datatype.string", "Error details when the workflow fails; empty on success."),
];

// ---- activity helpers ----
const act = (type, name, title, description, properties, extra = {}) => ({
  unique_name: id("definition_activity", `act:${title}`),
  name, title, type, base_type: "activity",
  properties: { continue_on_failure: false, description, display_name: title, skip_execution: false, ...properties },
  object_type: "definition_activity",
  ...extra,
});
const out = (a, field) => `$activity.${a.unique_name}.output.${field}$`;
const jp = (a, name) => `$activity.${a.unique_name}.output.jsonpath_queries.${name}$`;

const setOutputs = (title, { result, code, message, error }) =>
  act("core.set_multiple_variables", "Set Variables", title, "Sets the four standard workflow outputs.", {
    variables_to_update: [
      { variable_to_update: v.result, variable_value_new: result },
      { variable_to_update: v.statusCode, variable_value_new: code },
      { variable_to_update: v.statusMessage, variable_value_new: message },
      { variable_to_update: v.errorMessage, variable_value_new: error },
    ],
  });

const complete = (title, type, message) =>
  act("logic.completed", "Completed", title, "Ends the workflow run.", { completion_type: type, result_message: message });

const ifThen = (title, description, condition, actions) =>
  act("logic.if_else", "Condition Block", title, description, { conditions: [] }, {
    blocks: [{
      unique_name: id("definition_activity", `act:${title} - yes`),
      name: "Condition Branch", title: `${title} - yes`, type: "logic.condition_block", base_type: "activity",
      properties: { condition, continue_on_failure: false, display_name: `${title} - yes`, skip_execution: false },
      object_type: "definition_activity",
      actions,
    }],
  });

const group = (title, description, actions) =>
  act("logic.group", "Group", title, description, { display_as_suggestion: false }, { actions });

// ---- 1. parse + check the request ----
const parse = act("corejava.jsonpathquery", "JSONPath Query", "Parse site request",
  "Reads the fields the workflow needs for its own checks and outputs. The YAML itself is validated in GitHub by nac-validate.", {
    action_timeout: 180,
    input_json: v.request,
    jsonpath_queries: [
      ["site", "$.site"],
      ["request_id", "$.request_id"],
      ["yaml", "$.yaml"],
    ].map(([name, query]) => ({
      jsonpath_query: query, jsonpath_query_name: name, jsonpath_query_type: "string",
      zdate_type_format: "yyyy-MM-dd'T'HH:mm:ssZ",
    })),
  });

const either = (...conds) => conds.reduce((a, b) => ({ left_operand: a, operator: "or", right_operand: b }));
const isEmpty = (x) => ({ left_operand: x, operator: "eq", right_operand: "" });

const incomplete = ifThen("Reject incomplete request",
  "Stops before calling GitHub when site, request_id or yaml is missing.",
  either(isEmpty(jp(parse, "site")), isEmpty(jp(parse, "request_id")), isEmpty(jp(parse, "yaml"))),
  [
    setOutputs("Set outputs - incomplete request", {
      result: "Failure", code: "400", message: "Site request rejected",
      error: "Site Request must be a JSON object with site, request_id and yaml (plus intent and requested_by).",
    }),
    complete("End - incomplete request", "failed-completed", "Incomplete site request"),
  ]);

// ---- 2. forward to GitHub ----
// The input is inserted verbatim as client_payload, so the YAML keeps its own JSON string
// escaping from the caller and is never re-encoded here.
const dispatch = act("web-service.http_request", "HTTP Request", "GitHub - dispatch site request",
  `Sends the request to ${REPOSITORY} as a repository_dispatch event (${EVENT_TYPE}). GitHub returns 204 with no body; the Site request Action then opens the pull request.`,
  {
    action_timeout: 180,
    allow_auto_redirect: true,
    allow_headers_redirect: false,
    body: `{"event_type":"${EVENT_TYPE}","client_payload":${v.request}}`,
    content_type: "application/json",
    continue_on_error_status_code: true,
    custom_headers: [
      { name: "Authorization", value: `Bearer ${v.githubToken}` },
      { name: "Accept", value: "application/vnd.github+json" },
      { name: "X-GitHub-Api-Version", value: "2022-11-28" },
      { name: "User-Agent", value: "network-as-code-meraki" },
    ],
    method: "POST",
    relative_url: `/repos/${REPOSITORY}/dispatches`,
    runtime_user: { target_default: true },
    target: { use_workflow_target: true },
  });

const ghFailed = ifThen("Handle GitHub error", "Anything other than 204 means GitHub did not accept the event.",
  { left_operand: out(dispatch, "status_code"), operator: "ne", right_operand: 204 },
  [
    setOutputs("Set outputs - GitHub error", {
      result: "Failure", code: out(dispatch, "status_code"),
      message: `GitHub rejected the site request for ${jp(parse, "site")}`,
      error: out(dispatch, "response_body"),
    }),
    complete("End - GitHub error", "failed-completed", "GitHub repository_dispatch failed"),
  ]);

// ---- 3. success ----
const branch = `nac/site/${jp(parse, "site")}/${jp(parse, "request_id")}`;
const dispatched = group("Report dispatched", "GitHub accepted the request.", [
  setOutputs("Set outputs - dispatched", {
    result: "Dispatched", code: "204",
    message: `Site request ${jp(parse, "request_id")} for ${jp(parse, "site")} sent to ${REPOSITORY}. ` +
      `Pull request branch: ${branch}. ` +
      `Pull requests: https://github.com/${REPOSITORY}/pulls?q=is%3Apr+head%3A${branch} ` +
      `Runs: https://github.com/${REPOSITORY}/actions/workflows/site-request.yml`,
    error: "",
  }),
  complete("End - dispatched", "succeeded", "Site request sent to GitHub"),
]);

// The editor limits descriptions to 1,024 characters.
const description = `Network as Code for Meraki: turns a site request into a GitHub pull request.

Purpose: an AI agent (or a person) writes a Network as Code site file for the official netascode Meraki data model and runs this workflow with it as Site Request. The workflow forwards it to the GitHub repository, where Actions run nac-validate, open a pull request and post a Terraform plan. Merging the pull request applies it with the netascode/nac-meraki Terraform module.

Prerequisites: set the GitHub Token Secure String to a fine-grained token for the repository with Contents read/write. Target GitHub API needs no account key.

Limitations: one site per run; this workflow never changes Meraki itself. The repository is fixed in the HTTP step URL.

Dependencies: none.`;
if (description.length > 1024) throw new Error(`description is ${description.length} chars; the limit is 1024`);

const exported = {
  workflow: {
    unique_name: WF,
    name: "Network as Code for Meraki - Create Site PR",
    title: "Network as Code for Meraki - Create Site PR",
    type: "generic.workflow",
    base_type: "workflow",
    variables,
    properties: {
      atomic: { is_atomic: false },
      delete_workflow_instance: false,
      description,
      display_name: "Network as Code for Meraki - Create Site PR",
      runtime_user: { target_default: true },
      target: { target_type: "web-service.endpoint", target_id: T_GITHUB, execute_on_workflow_target: true },
    },
    object_type: "definition_workflow",
    actions: [
      group("Parse and check request", "Reads the Site Request and stops early if it is incomplete.", [parse, incomplete]),
      dispatch,
      ghFailed,
      dispatched,
    ],
    categories: [CAT],
    metadata: {
      ui_metadata: {
        variable_order: {
          export: {
            inputs: variables.filter((x) => x.properties.scope === "input").map((x) => x.unique_name),
            outputs: variables.filter((x) => x.properties.scope === "output")
              .sort((a, b) => a.properties.name.localeCompare(b.properties.name)).map((x) => x.unique_name),
          },
        },
      },
    },
  },
  categories: {
    [CAT]: {
      unique_name: CAT, name: "Network as Code for Meraki", title: "Network as Code for Meraki", type: "basic.category",
      base_type: "category", description: "Network configuration managed from Git.",
      category_type: "system", object_type: "category",
    },
  },
  targets: {
    [T_GITHUB]: {
      unique_name: T_GITHUB, name: "GitHub API", title: "GitHub API", type: "web-service.endpoint",
      base_type: "target", object_type: "definition_target",
      properties: {
        description: "GitHub REST API. Authentication is the GitHub Token Secure String sent as a header, so no account key is attached.",
        disable_certificate_validation: false, display_name: "GitHub API", host: "api.github.com",
        ignore_proxy: false, is_https_proxy: false, no_runtime_user: true, port: 443, protocol: "https",
      },
    },
  },
};

const unusedIds = Object.keys(IDS).filter((k) => !k.startsWith("_") && !used.has(k));
if (unusedIds.length) console.warn("unused IDs:", unusedIds.join(", "));
fs.writeFileSync(process.argv[2], JSON.stringify(exported, null, 2) + "\n");
console.log("wrote", process.argv[2]);
