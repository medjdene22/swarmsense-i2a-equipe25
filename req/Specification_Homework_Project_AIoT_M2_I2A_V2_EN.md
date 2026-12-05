# Design of an Innovative AIoT System: from Measurement to Intelligence, from Edge to Cloud

**Specification – Embedded systems, IoT and applied AI (Edge · Fog · Cloud · virtual machines)**

> **Mandatory homework project** — UMBB, Master 2 I2A, module *Embedded Systems and IoT (UEM)*, academic year 2026–2027.
> Converted from `Specification_Homework_Project_AIoT_M2_I2A_V2_EN.pdf` (Version 2, October 15, 2026).

| Field | Value |
|---|---|
| Level / Specialty | Professional Master 2 – Applied Artificial Intelligence (I2A), Computer Science track |
| Module | Embedded Systems and IoT (UEM) – Semester 3 – Coefficient 2, Credits 4 |
| Academic year | 2026 – 2027 |
| Instructor in charge | Dr. Djerbi – State Doctorate in Computer Science, LIMOSE Laboratory |
| Type of assessment | Mandatory, graded project (homework), included in continuous assessment |
| Contact and deliverable submission | r.djerbi@univ-boumerdes.dz |
| Document version | Version 2 (October 15, 2026): added Annex F, simulation and Edge – Fog – Cloud connection guide |

*People's Democratic Republic of Algeria — Ministry of Higher Education and Scientific Research — M'Hamed Bougara University, Boumerdes (UMBB) — Faculty of Sciences, Department of Computer Science — LIMOSE Laboratory.*

---

## Contents

1. [Context and objectives](#1-context-and-objectives)
2. [Organization: imposed framework, free theme](#2-organization-imposed-framework-free-theme)
3. [Mandatory technical requirements](#3-mandatory-technical-requirements)
4. [AI component and Edge – Fog – Cloud architecture (core of the project)](#4-ai-component-and-edge--fog--cloud-architecture-core-of-the-project)
5. [Simulation, tools and hardware](#5-simulation-tools-and-hardware)
6. [Planning: Gantt chart](#6-planning-gantt-chart)
7. [Deliverables and submission rules](#7-deliverables-and-submission-rules)
8. [Evaluation](#8-evaluation)
9. [Academic integrity and use of generative AI](#9-academic-integrity-and-use-of-generative-ai)
- [Annex A – Team registration form](#annex-a--team-registration-form)
- [Annex B – Standard report outline](#annex-b--standard-report-outline)
- [Annex C – Startup file (Startup track)](#annex-c--startup-file-startup-track)
- [Annex D – Pre-submission checklist](#annex-d--pre-submission-checklist)
- [Annex E – Contribution sheet](#annex-e--contribution-sheet)
- [Annex F – Simulation guide: limits, rules and Edge – Fog – Cloud connection](#annex-f--simulation-guide-limits-rules-and-edge--fog--cloud-connection)

---

## Key dates

| Milestone | Date |
|---|---|
| Team formation and submission of the registration form (Annex A) | Sunday, November 1, 2026 |
| Milestone 1: project sheet (problem, idea, preliminary state of the art, initial Gantt) | Sunday, November 15, 2026 |
| Milestone 2: Edge/Fog/Cloud architecture and first simulated prototype | Sunday, December 6, 2026 |
| Milestone 3: working AI pipeline and operational MQTT communication | Sunday, December 20, 2026 |
| Final ZIP submission by e-mail (a single version) | Sunday, January 3, 2027, 11:59 PM |
| Live demonstrations on PC | Sunday, January 10 to Thursday, January 14, 2027 |

These dates are indicative: they may be adjusted according to the university calendar (exam and holiday periods). Any change will be announced by the instructor.

---

## 1. Context and objectives

This module trains students to design intelligent embedded systems in connected environments. Lab sessions take place mostly in simulation, because hardware is limited for a large cohort. This project complements the lab sessions: it requires each team to master a real end-to-end AIoT chain and to produce work that can become a PFE (end-of-study project) topic, a scientific publication or a startup.

By the end of the project, the student must be able to:

- program an ESP32/NodeMCU node that collects data and runs real-time tasks (FreeRTOS);
- design a complete Edge – Fog – Cloud architecture and justify the placement of each function;
- make the layers communicate through suitable protocols (MQTT, HTTP/REST) in a secure way;
- store, visualize and prepare data for AI;
- train, compress, deploy and quantitatively evaluate an AI model on each layer (TinyML on the Edge, inference on the Fog, training on the Cloud);
- plan a project (Gantt chart), document it and defend it orally.

## 2. Organization: imposed framework, free theme

The project combines two approaches: the technical framework is imposed (requirements, architecture, deliverables, grading scheme), while the application theme is chosen by the team. This formula guarantees comparable work for grading, without restricting innovation.

### 2.1 Teams

- A team has 4 to 6 students. Members from different groups may team up.
- Each team appoints a project manager, who is the instructor's single point of contact and the sole sender of the final deliverable.
- Recommended roles: firmware/RTOS, communication and broker, data and storage, AI, architecture and infrastructure (VM/Docker), documentation and business. Every member must be able to explain the whole project.

### 2.2 Choice of theme

The theme is free, provided it addresses a real problem requiring AI as close to the field as possible. Suggested domains:

| Domain | Examples |
|---|---|
| Precision agriculture | irrigation, plant diseases, smart greenhouse, livestock |
| Industry 4.0 | predictive maintenance, quality control, operator safety, workshop energy |
| Energy and buildings | smart home, smart building, microgrid, consumption optimization |
| Health and well-being | patient monitoring, fall detection, indoor air quality |
| Mobility and logistics | fleet, cold chain, parking, driving behavior detection |
| Environment | water and air quality, fire detection, waste management |

A theme outside the list is accepted if validated by the instructor. Two teams cannot address exactly the same subject: the first registration form submitted prevails, and the instructor will keep a register of themes.

### 2.3 Two innovation tracks (not mutually exclusive)

| Track | What the team adds | For whom |
|---|---|---|
| Research | Research question, hypotheses, state of the art of at least 10 references, reproducible experimental protocol, results with repetitions, limitations, targeted journal or conference. | Teams aiming for a research PFE or a publication |
| Startup | Business file: market study, target customers, customer ROI, Business Model Canvas, MVP (Annex C). | Teams aiming for a product or a company |

## 3. Mandatory technical requirements

All teams must satisfy the requirements below, which cover the six chapters of the syllabus. The AI component (E7) is the core of the project and is detailed in Section 4.

| Id | Minimum requirement | Chap. | Expected evidence |
|---|---|---|---|
| E1 | Problem statement, target users, embedded constraints (energy, memory, latency, cost); justification for choosing an embedded system rather than a conventional solution. | I | Report Sections 1 and 2 |
| E2 | Firmware structured in at least 3 FreeRTOS tasks (acquisition, processing/inference, communication), exchanges through a queue or semaphore, at least one interrupt or timer; justification of periods and priorities. | II | Code, task timing diagram |
| E3 | Acquisition from at least 3 sensors (real or simulated), preprocessing (filtering, normalization), structured (JSON or CSV) and timestamped data. | III | Code, data sample |
| E4 | Edge – Fog – Cloud architecture diagram: topology, data flows, justification of function placement (latency, bandwidth, security). | IV | Diagram and report Section 3 |
| E5 | MQTT communication with a broker (e.g. Mosquitto): hierarchical topics, justified QoS; an HTTP/REST interface; security (TLS or authentication with access control). Link options: Annex F.4. | V | Configuration, logs, screenshots |
| E6 | Storage (SQLite, MySQL, MongoDB or InfluxDB) on the Fog or the Cloud and a dashboard (Node-RED, Grafana, Streamlit or Matplotlib). | VI | Screenshots and scripts |
| E7 | Embedded and distributed AI: model trained, compressed, deployed on at least two layers, with a quantified comparative study (Section 4; implementation: Annex F.6). | VI and IV | Notebooks, results, report |
| E8 | Reproducible simulation (Wokwi, Tinkercad or equivalent) with execution instructions; the project must work without physical hardware. | All | Public link, README |

## 4. AI component and Edge – Fog – Cloud architecture (core of the project)

### 4.1 Role of each layer

The team must implement the three layers, even in simulated form, and assign specific AI functions to each.

| Layer | Expected AI functions | Realization in simulation | Real hardware (bonus) |
|---|---|---|---|
| **Edge** (sensor node) | Preprocessing, anomaly detection or lightweight classification (TinyML), quantized model (int8), immediate decision. | ESP32 under Wokwi; model exported to C (TensorFlow Lite Micro, emlearn, micromlgen, Edge Impulse). Otherwise, emulation of the constraints (size, RAM, latency) in Python, justified in the report. | NodeMCU/ESP32, Arduino |
| **Fog** (local gateway) | Heavier inference (scikit-learn, ONNX, lightweight CNN), multi-sensor fusion, aggregation, local decision, buffer in case of network outage. | Linux virtual machine (VirtualBox, WSL2) or Docker containers: Mosquitto, Node-RED and an inference service. | Raspberry Pi 3 |
| **Cloud** (central platform) | Training and retraining, dataset management, model versioning, global dashboard, drift detection. | Local VM or free cloud, Google Colab, Docker Compose, REST API (FastAPI or Flask). | VM on a public cloud (free tier) |

### 4.2 Mandatory comparative study

Each team compares at least three inference placement scenarios: (S1) all-Cloud, (S2) Fog, (S3) Edge; it may add a hybrid scenario. Measurements are made in simulation and reported in a quantified table, accompanied by graphs and a discussion.

| Metric | What to measure or estimate |
|---|---|
| Model quality | Accuracy, recall, F1 (or mean error for regression), on a separate test set. |
| Latency | End-to-end delay from measurement to decision (ms), with mean and standard deviation over several repetitions. |
| Embedded resources | Model size (KB), RAM and Flash used, inference time. |
| Network | Volume of data transmitted (bytes per minute) depending on the scenario. |
| Energy | Estimated node consumption (mAh or mW), with the estimation method explained. |
| Robustness | Behavior in case of network outage, message loss or broker failure. |
| Cost | Estimated hardware and infrastructure cost (in DA) for each scenario. |

The conclusion must recommend a placement of functions among Edge, Fog and Cloud and justify this trade-off with the measurements.

### 4.3 Model life cycle

- **Data:** public dataset or dataset generated by the simulation, at least 1,000 samples, source and generation method documented, training/validation/test split without data leakage.
- **Modeling:** a simple reference (baseline) and a more advanced model, with comparison.
- **Compression:** quantization, pruning or distillation for Edge deployment, with the accuracy loss measured.
- **Deployment:** each model placed on its layer (Edge, Fog, Cloud), with the model delivery mode (file, MQTT, API).
- **Monitoring:** monitoring of prediction quality and a retraining criterion.

### 4.4 Innovation ideas (optional, rewarded)

- Dynamic offloading: decide at runtime whether inference runs on the Edge, the Fog or the Cloud depending on load, latency and battery.
- Federated learning or continuous retraining with remote model update (OTA).
- AI-driven adaptive sampling rate to save energy.
- Data drift detection, digital twin, embedded explainability.
- AIoT security: intrusion or anomaly detection on MQTT traffic.

## 5. Simulation, tools and hardware

- **Mandatory simulation:** Wokwi, Tinkercad Circuits, or any equivalent simulator chosen by the team, with a public link to the project.
- **Recommended tools:** Arduino IDE or PlatformIO, FreeRTOS, Mosquitto, Node-RED, Grafana, Docker or VirtualBox, Python (scikit-learn, TensorFlow/TFLite, PyTorch/ONNX), Google Colab, GitHub.
- **Real hardware:** optional and rewarded with a bonus. Teams without hardware are not penalized. A demonstration on real hardware must be documented (photos, video, wiring diagram).
- **Annex F:** limits of simulation, permitted rules, connecting the simulated Edge to the Fog and the Cloud, and implementing TinyML in simulation. It must be read before starting.
- The instructor can occasionally lend a Raspberry Pi 3, an Arduino board or a NodeMCU for a validation session, subject to availability.

## 6. Planning: Gantt chart

Each team prepares a Gantt chart covering the period from November 1, 2026 to January 14, 2027, using a free tool of its choice (GanttProject, Excel, Notion, TeamGantt, Mermaid…). The chart must contain:

- at least 15 tasks grouped into work packages, each with a duration, an owner and its dependencies;
- milestones M0 to M3 (J0 to J3) and the final submission, as well as the critical path;
- an initial version (submitted at Milestone 1) and a final "planned versus actual" version, with a short paragraph analyzing the deviations.

Indicative work packages:

| WP | Content | Indicative period |
|---|---|---|
| WP1 | Scoping, theme selection, state of the art | November 1 – 15 |
| WP2 | Edge/Fog/Cloud architecture design | November 15 – December 6 |
| WP3 | Firmware, RTOS and sensor acquisition | November 15 – December 6 |
| WP4 | Communication, broker and security | November 29 – December 20 |
| WP5 | Storage and dashboards | November 29 – December 20 |
| WP6 | AI: data, model, compression, deployment | November 22 – December 27 |
| WP7 | Experiments and comparative study | December 13 – 30 |
| WP8 | Report, video, code repository | December 13 – January 3 |
| WP9 | Startup file (if applicable) | November 22 – December 27 |
| WP10 | Demonstration preparation | December 27 – January 10 |

## 7. Deliverables and submission rules

### 7.1 Contents of the ZIP archive

The deliverable is a single ZIP archive named `SEI2027_Equipe-XX.zip`, following this folder structure (folder names are kept exactly as prescribed):

| Folder | Mandatory content |
|---|---|
| `00_Equipe` | Team sheet and contribution table (Annex E), declaration of generative AI tool usage. |
| `01_Rapport` | Report in PDF format, 15 to 25 pages excluding annexes, in scientific article format (outline in Annex B). |
| `02_Code_Source` | Sub-folders `edge/`, `fog/`, `cloud/` and `ia/`; README file explaining installation and execution; `requirements.txt`, `docker-compose.yml` or equivalent; training notebooks; commented and executable code. |
| `03_Simulation` | Text file with the public Wokwi/Tinkercad links; project files (`diagram.json`, sketch); screenshots; proof of the Edge – Fog – Cloud chain (broker logs, Docker logs, network capture, video) according to Annex F.2. |
| `04_Donnees` | Dataset or generation script; description of the variables and the collection method. |
| `05_Planification` | Initial and final Gantt chart (PDF) and source file. |
| `06_Presentation` | Defense slides in PowerPoint/PDF format. |
| `07_Video` | Demonstration video of 3 to 5 minutes, or access link in a text file. |
| `08_Startup` (if applicable) | Market study, customer ROI, BMC, MVP (Annex C). |
| `09_Materiel_reel` (bonus) | Photos, wiring diagram, video, measurement log on physical hardware. |

### 7.2 Submission rules

- **Recipient:** r.djerbi@univ-boumerdes.dz. Exact subject line: `[M2-I2A][SEI][PROJET]-Equipe XX`. The other team members are in copy.
- **One version, one submission:** the first version received is the only one taken into account. No resubmission, correction or addition will be accepted, including for a forgotten item or a broken link. Teams therefore check their archive with the checklist in Annex D before sending.
- **Deadline:** Sunday, January 3, 2027 at 11:59 PM (Algiers time). The time of receipt of the message is authoritative; a late submission is not taken into account.
- **Archive size:** 20 MB maximum. Large files (videos, datasets) are placed on a link (Google Drive, GitHub, Zenodo) indicated in the README, with open access and no modification after the deadline.
- The archive contains no executable (`.exe`) and no password.

### 7.3 Demonstration

Each team presents its project in a live demonstration on PC (10 minutes), followed by questions (5 to 8 minutes), from Sunday, January 10 to Thursday, January 14, 2027. The order of presentation will be published in advance. The demonstration shows: nominal operation, the injection of an anomaly or a failure, and the comparison of the Edge/Fog/Cloud scenarios. All members speak and answer individually.

## 8. Evaluation

The project is graded out of 20 and included in the module's continuous assessment grade (40% of the final grade, the rest being the in-person semester exam).

| Criterion | Points | What is evaluated |
|---|---:|---|
| Problem statement, state of the art, team specification | 2 | Relevance of the problem, rigor of the scoping (E1) |
| Edge – Fog – Cloud architecture | 4 | Quality of the design, justification of placement, use of VMs or containers (E4) |
| Real-time firmware, acquisition and communication | 3 | FreeRTOS, sensors, MQTT, REST, security (E2, E3, E5) |
| AI: data, model, deployment and comparative study | 6 | Data quality, models, compression, measurements and analysis of the scenarios (E7) |
| Storage and visualization | 1 | Database and dashboard (E6) |
| Report, Gantt and reproducibility | 2 | Clarity, scientific quality, executable code, README (E8) |
| Demonstration and defense | 2 | Mastery of the subject, clarity, individual answers |
| **Total** | **20** | |

### Bonus points

| Bonus | Points | Condition |
|---|---:|---|
| Innovation (originality of the idea and method) | 0 to 2 | New idea or original approach, supported by the state of the art and validated by the results |
| Implementation on real hardware | 0 to 1 | Documented and demonstrated physical prototype |
| Complete startup file (Annex C) | 0 to 1 | Consistent and quantified market study, ROI, BMC and MVP |

The final project grade is capped at 20/20. No penalty is applied to teams that do not use real hardware.

### Individual grade

The team grade serves as the basis. The individual grade may be adjusted by ± 3 points at most according to the defense (individual questions), the contribution table and the code repository history (commits).

## 9. Academic integrity and use of generative AI

- The use of generative AI tools is allowed if declared (tool, usage, parts concerned) in a statement attached to the file. The student must be able to explain and modify any code or text they present.
- Code and texts are compared across teams. Plagiarism, uncited reuse of existing work or fabrication of results results in a zero grade for the members concerned.
- Every source (article, dataset, library, code repository) is cited in the references.
- A regular commit history distributed among the members is expected.

---

## Annex A – Team registration form

To be returned by e-mail before Sunday, November 1, 2026.

| Field | Response |
|---|---|
| Team name and number | |
| Project manager (name, e-mail, phone) | |
| Members | *(see table below)* |
| Provisional project title | |
| Application domain | |
| Real problem addressed and target audience | |
| Innovative idea envisaged | |
| Track chosen | ☐ Research ☐ Startup ☐ Both |
| Hardware | ☐ Simulation only ☐ Simulation and real hardware |
| Planned simulators and tools | |

| No. | Last name & First name | Gr | ID number | e-mail |
|---:|---|---|---|---|
| 1 | | | | |
| 2 | | | | |
| 3 | | | | |
| 4 | | | | |
| 5 | | | | |
| 6 | | | | |

## Annex B – Standard report outline

| Part | Content |
|---|---|
| Cover page and abstract | Title, team, 200-word abstract in French and English, keywords. |
| 1. Introduction | Context, problem statement, objectives, team contributions. |
| 2. State of the art | Related work (at least 10 recent references), positioning, what is new. |
| 3. Design | Requirements, Edge/Fog/Cloud architecture, hardware and software choices, diagrams. |
| 4. Implementation | Firmware and RTOS tasks, communication and security, storage, dashboards. |
| 5. AI component | Data, models, compression, deployment per layer. |
| 6. Experiments | Protocol, quantified results labeled [M], [I] or [E], comparative study of scenarios, discussion, "Limits of the simulation" box (Annex F.8). |
| 7. Innovation and outlook | Contributions, limitations, possible next steps: PFE, publication, startup. |
| 8. Conclusion | Summary and recommendation for the placement of functions. |
| References | Consistent style (IEEE or APA). |
| Annexes | Gantt, contribution table, AI tool usage declaration, code excerpts. |

## Annex C – Startup file (Startup track)

| Element | Expected content |
|---|---|
| Problem and value proposition | The problem experienced by the customer, the AIoT solution, the measurable benefit. |
| Target customers | Segments (for example cement plants, farms, SMEs), persona, purchasing decision-maker, interviews or surveys carried out. |
| Market study | Market size (TAM, SAM, SOM) in Algeria, the Maghreb and Africa, trends, competitors and alternatives, competitive advantage. |
| Customer ROI | Customer annual gains (avoided failures, energy saved, yield gained), with quantified assumptions in DA and sources. Annual costs (hardware, installation, subscription, maintenance). ROI (%) = (annual gains − annual costs) ÷ initial investment × 100; payback period = investment ÷ annual net gain. |
| Business Model Canvas | The 9 blocks: segments, value proposition, channels, customer relationships, revenue streams, resources, activities, partners, cost structure. |
| MVP | Minimum features, hypotheses to validate, success indicators (detection rate, response time, estimated savings), pilot plan at a customer (location, duration, success criteria). |
| Business model | Price (hardware sales, software subscription), prototype cost price (bill of materials in DA), margin. |
| Risks and compliance | Technical risks, data protection, standards, supplier dependency, security & safety. |
| Roadmap | 12-month steps: prototype, pilot, first sale, targeted funding. |

## Annex D – Pre-submission checklist

- [ ] The ZIP archive opens correctly and follows the folder structure of Section 7.1.
- [ ] The file name and the message subject follow the requested format.
- [ ] The Wokwi/Tinkercad, GitHub and Drive links are public and work without logging in.
- [ ] The README allows an outside person to reproduce the simulation and the results.
- [ ] The code runs from a clean installation; no secret key is included.
- [ ] The report contains the quantified Edge/Fog/Cloud comparative study, each measurement being labeled [M], [I] or [E], and the "Limits of the simulation" box.
- [ ] The Gantt chart (initial and final), the contribution table and the AI usage declaration are present.
- [ ] The archive size does not exceed 20 MB.
- [ ] The project manager has put all members in copy.

## Annex E – Contribution sheet

| Member | Tasks carried out | Contribution (%) | Commits |
|---|---|---|---|
| | | | |
| | | | |
| | | | |
| | | | |
| | | | |
| | | | |

The sum of the contributions must equal 100%.

## Annex F – Simulation guide: limits, rules and Edge – Fog – Cloud connection

This annex answers a simple question: can the whole project be carried out without hardware? The answer is yes, provided you know the limits of the simulator, declare them, and work around them through method. The guiding principle is: **measure what is measurable, estimate the rest, and state clearly which is which.**

### F.1 What the simulator allows and its limits

| Element | In simulation (Wokwi) | Limit and rule to follow |
|---|---|---|
| Wi-Fi, MQTT, HTTP | Yes: the "Wokwi-GUEST" network (no password) gives Internet access through Wokwi's public gateway. | Without a private (paid) gateway, the simulated ESP32 cannot reach a server installed on the student's PC: see F.4. |
| FreeRTOS | Yes: tasks, queues and semaphores of the Arduino-ESP32 core. | Execution times are indicative, not those of a real board. |
| Sensors | Yes: DHT22, MPU6050, potentiometer, photoresistor, etc., adjustable by hand. | Hand-adjusted values are not realistic: replay a dataset to train and test (F.6). |
| TinyML | Yes, through the two routes described in F.6. | The simulator's inference time may differ greatly from a real ESP32: it is declared "indicative". |
| Energy | Not reliably measurable. | Estimation by calculation from datasheets, with cited assumptions. |
| Fog and Cloud | Yes, on the student's PC (VM, WSL2, Docker) or on a free cloud offer. | Plan for about 8 GB of RAM for the VM; within a team, a single PC is enough to host the Fog. |

### F.2 Simulation rules

**What is allowed**

- Wokwi, Tinkercad or any equivalent simulator for the Edge node; a public or freely hosted MQTT broker for the Edge → Fog link; a tunnel to a local broker; a node emulated in Python (paho-mqtt) for security, load or large-scale anomaly tests.
- Replaying a dataset (public or generated) instead of real sensors, provided its source and generation are described.
- Python emulation of the Edge model, only if its deployment in the simulator is impossible, with written justification and the constraints (size, RAM, latency) respected.

**What is mandatory**

- The simulated Edge node runs the C/C++ code (or MicroPython) intended for the ESP32, not a mere rewrite in Python.
- The Edge → Fog link goes through a real MQTT network (not a shared file), and the Fog sends its data to the Cloud via REST or an MQTT bridge.
- Each value in the measurement table carries a label: **[M]** measured, **[I]** indicative (simulator), **[E]** estimated by calculation, with the method (F.7).
- The report contains a "Limits of the simulation" box (template in F.8).
- **Credential security:** on a public broker, topics are prefixed by the team (`m2i2a/equipeXX/…`), no personal data is published, and no password appears in a publicly shared Wokwi project (provide a configuration file in the ZIP).
- Evidence to include in `03_Simulation`: serial monitor screenshots, broker logs (`mosquitto_sub -v`), Docker logs, network capture of the simulator and a video of the complete chain.

### F.3 Reference architecture

```mermaid
flowchart LR
  subgraph EDGE["EDGE — simulated ESP32 (Wokwi)"]
    E1["FreeRTOS tasks:<br/>acquisition · inference · communication"]
    E2["Virtual sensors or replay of the dataset"]
    E3["TinyML: embedded model<br/>(exported C or TFLite Micro)"]
  end

  subgraph FOG["FOG — Linux VM or Docker"]
    F1["Mosquitto broker"]
    F2["Node-RED"]
    F3["Inference service<br/>(scikit-learn, ONNX)"]
    F4["Local database (SQLite)<br/>Local decision, buffer"]
  end

  subgraph CLOUD["CLOUD — VM or free tier"]
    C1["REST API (FastAPI)<br/>Database"]
    C2["Training (Colab, Python)<br/>Model versions"]
    C3["Global dashboard<br/>Drift detection"]
  end

  E1 -- MQTT --> F1
  E2 --> E1
  E3 --> E1
  F1 --> F3
  F1 --> F2
  F3 --> F4
  F3 -- "HTTPS / REST" --> C1
  C2 -- "new model" -.-> F3
  F3 -- "model parameters" -.-> E3
  F4 -.-> C2
  C1 --> C3
```

*Figure F.1 – Complete reference chain: simulated Edge, Fog and Cloud, with the direction of data and model updates.*

Legend: solid arrow = data; dashed arrow = model update.
Wi-Fi link "Wokwi-GUEST" to an MQTT broker: public · free hosted (TLS) · local + tunnel · Wokwi private gateway (paid).

### F.4 Connecting the simulated Edge to the Fog: five options

| Option | Principle | Advantages | Limits |
|---|---|---|---|
| **A. Public broker** (e.g. broker.emqx.io, broker.hivemq.com) | The simulated ESP32 and the Fog service connect to the same public broker, with topics unique to each team. | No installation, free, ideal to get started. | Traffic visible to everyone; no TLS or ACL under your control; broker sometimes unavailable. |
| **B. Free hosted broker** (free tier of a cloud MQTT service, e.g. HiveMQ Cloud or EMQX Cloud) | A free account gives a private broker with credentials and TLS; the ESP32 connects through a secure connection (`WiFiClientSecure`). | Demonstrable security (TLS, authentication) without installation. | Quotas and conditions to check at the project date; certificate to configure. |
| **C. Local Mosquitto + tunnel** (e.g. ngrok) | Mosquitto runs in Docker on the PC; a TCP tunnel exposes port 1883 at a public address that Wokwi can reach. | Fully controlled broker (ACL, passwords). | Account required; changing address on the free tier; conditions to check. |
| **D. Wokwi private gateway** | The simulated ESP32 accesses the PC with the name `host.wokwi.internal`. | Simple and private, everything stays local. | Reserved for paying Wokwi subscribers; usable if a member or the institution has a subscription. |
| **E. Python-emulated node** | A `paho-mqtt` script plays the role of the node and publishes to the local Mosquitto. | Security (TLS, ACL), load and outage tests without limit. | Complements the Wokwi node without replacing it. |

**Recommended strategy.** For the demonstration, use option A or B with the Wokwi node. For the security requirement (E5), configure your own Mosquitto with passwords and ACLs (option C or E) or use the TLS of option B, and prove it with screenshots and logs.

### F.5 Step by step: from Edge to Cloud

#### Step 1 – Edge: the Wokwi project (ESP32)

Create an ESP32 project in Wokwi with the `PubSubClient` and `ArduinoJson` libraries.

Minimal structure: an acquisition task, a queue, a communication task (the TinyML inference task from F.6 fits between the two).

```cpp
#include <WiFi.h>
#include <PubSubClient.h>
#include <ArduinoJson.h>

const char* MQTT_HOST = "broker.emqx.io";   // options A to D of F.4
const int   MQTT_PORT = 1883;
const char* TOPIC = "m2i2a/equipe07/edge/capteurs";
WiFiClient net; PubSubClient mqtt(net);
QueueHandle_t q;                            // queue between tasks

void taskAcq(void*) {                       // task 1: acquisition
  for (;;) {
    float v[3] = { readTemp(), readHum(), readVib() }; // to be written
    xQueueSend(q, v, 0);
    vTaskDelay(pdMS_TO_TICKS(1000));
  }
}

void taskCom(void*) {                       // task 3: publishing
  float v[3]; char buf[160];
  for (;;) {
    if (!mqtt.connected()) mqtt.connect("esp32-equipe07-edge");
    if (xQueueReceive(q, v, pdMS_TO_TICKS(500))) {
      JsonDocument d; d["t"] = v[0]; d["h"] = v[1];
      d["vib"] = v[2]; d["ts"] = millis();
      serializeJson(d, buf); mqtt.publish(TOPIC, buf);
    }
    mqtt.loop();
  }
}

void setup() {
  WiFi.begin("Wokwi-GUEST", "", 6);         // channel 6: fast connection
  while (WiFi.status() != WL_CONNECTED) delay(100);
  mqtt.setServer(MQTT_HOST, MQTT_PORT);
  q = xQueueCreate(8, sizeof(float) * 3);
  xTaskCreate(taskAcq, "acq", 4096, NULL, 2, NULL);
  xTaskCreate(taskCom, "com", 6144, NULL, 1, NULL);
}

void loop() { vTaskDelay(portMAX_DELAY); }
```

#### Step 2 – Fog: Linux VM or WSL2 with Docker

Three containers: the Mosquitto broker, Node-RED (flows and local dashboard) and a Python inference service. `docker-compose.yml` file:

```yaml
services:
  mosquitto:
    image: eclipse-mosquitto:2
    ports: ["1883:1883"]
    volumes: ["./mosquitto/config:/mosquitto/config"]
  nodered:
    image: nodered/node-red
    ports: ["1880:1880"]
    volumes: ["nodered_data:/data"]
  fog:
    build: ./fog                 # Python inference service
    depends_on: [mosquitto]
    environment:
      CLOUD_URL: https://your-cloud-address/api/mesures
volumes:
  nodered_data:
```

**Broker security (requirement E5):** `mosquitto.conf` file, then creation of the users with the `mosquitto_passwd` command.

```conf
# mosquitto/config/mosquitto.conf
listener 1883
allow_anonymous false
password_file /mosquitto/config/passwd
acl_file /mosquitto/config/acl

# mosquitto/config/acl
user edge07
topic write m2i2a/equipe07/edge/#
topic read m2i2a/equipe07/fog/#
user fog07
topic readwrite m2i2a/equipe07/#
```

**Fog inference service** (`fog/service.py`): it receives the measurements, applies the model, publishes the result and forwards it to the Cloud.

```python
import os, json, joblib, requests
import paho.mqtt.client as mqtt

model = joblib.load("model_fog.joblib")
CLOUD_URL = os.environ["CLOUD_URL"]

def on_message(c, userdata, msg):
    d = json.loads(msg.payload)
    y = int(model.predict([[d["t"], d["h"], d["vib"]]])[0])
    c.publish("m2i2a/equipe07/fog/resultats",
              json.dumps({"ts": d["ts"], "y": y}))
    requests.post(CLOUD_URL, json={**d, "y": y}, timeout=5)

cli = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
cli.username_pw_set("fog07", os.environ["MQTT_PASSWORD"])
cli.on_message = on_message
cli.connect("mosquitto", 1883)
cli.subscribe("m2i2a/equipe07/edge/#")
cli.loop_forever()
```

#### Step 3 – Cloud: API, database and training

The Cloud can be a second virtual machine (VirtualBox, WSL2) separate from the Fog, or a free tier from a cloud provider (to be checked at the project date). Google Colab is suitable for training, but does not provide a stable address to receive data: in that case, the Cloud reads an export of the database. Example API (launch with `uvicorn cloud:app --host 0.0.0.0 --port 8000`):

```python
from fastapi import FastAPI
from fastapi.responses import FileResponse
import sqlite3, json

app = FastAPI()
db = sqlite3.connect("cloud.db", check_same_thread=False)
db.execute("CREATE TABLE IF NOT EXISTS mesures(ts INT, payload TEXT)")

@app.post("/api/mesures")
def recevoir(m: dict):
    db.execute("INSERT INTO mesures VALUES (?, ?)", (m["ts"], json.dumps(m)))
    db.commit()
    return {"ok": True}

@app.get("/api/modele/latest")
def modele():
    return FileResponse("models/model_fog_latest.joblib")
```

#### Step 4 – Feedback loop: model update

- The Cloud retrains and deposits the new model version; the Fog downloads it through REST (`GET /api/modele/latest`) and reloads its service.
- For the Edge, a full OTA update is not required in simulation. It is simulated: the Fog publishes on the topic `…/edge/commande/modele` a retained message containing the new parameters (thresholds, coefficients of a small model) that the Edge applies upon receipt.

#### Step 5 – Verify and keep the evidence

- **Edge:** Wokwi serial monitor showing the connection and each publication.
- **Fog:** the command `mosquitto_sub -v -t "m2i2a/equipe07/#"` and Docker logs (`docker compose logs`).
- **Cloud:** API call (curl or browser) showing the measurements received and the model version served.

### F.6 TinyML at the Edge level in simulation

Yes, it is feasible, through two routes of increasing difficulty. In both cases, the model runs in the simulator as real embedded code; only its timing is unreliable (see F.7).

| Route | Tools | Where to run it | When to choose it |
|---|---|---|---|
| **1. Classical model exported to C** | scikit-learn (decision tree, small random forest, logistic regression, SVM) then `micromlgen` or `emlearn` to generate a `.h` file. | Wokwi web editor, no installation. | Recommended route for everyone: lightweight, reliable, browser-compatible. |
| **2. Quantized neural network** | Keras or TensorFlow, TensorFlow Lite int8 conversion, C array; TensorFlow Lite for Microcontrollers library; or Edge Impulse (generated Arduino library). | VS Code with PlatformIO and the Wokwi extension (or `wokwi-cli`): heavier compilation than in the browser. Free extension license to request (to be checked). | Teams aiming for innovation, a paper or a PFE on embedded AI. |

For Edge Impulse, the documentation indicates sketches tested with the Arduino-ESP32 core version 2.0.4: pin this version in the PlatformIO project in case of a compilation error. Public examples of Edge Impulse inference running in Wokwi exist (Espressif component of the Edge Impulse inference SDK) and can serve as a starting point.

#### Route 1 – from scikit-learn to the Wokwi sketch

```python
# Python (PC or Colab): training then export to C
from sklearn.ensemble import RandomForestClassifier
from micromlgen import port
clf = RandomForestClassifier(n_estimators=8, max_depth=6)
clf.fit(X_train, y_train)
open("model.h", "w").write(port(clf))   # to copy into the Wokwi project
```

```cpp
// Arduino (Wokwi): inference on the Edge node
#include "model.h"
Eloquent::ML::Port::RandomForest clf;
float x[3] = { t, h, vib };
int y = clf.predict(x);   // 0 = normal, 1 = anomaly
```

#### Route 2 – from the neural network to the C array

```python
import tensorflow as tf
conv = tf.lite.TFLiteConverter.from_keras_model(model)
conv.optimizations = [tf.lite.Optimize.DEFAULT]
conv.representative_dataset = lambda: (
    [x[None, :].astype("float32")] for x in X_train[:200])
conv.target_spec.supported_ops = [tf.lite.OpsSet.TFLITE_BUILTINS_INT8]
conv.inference_input_type = tf.int8
conv.inference_output_type = tf.int8
open("model.tflite", "wb").write(conv.convert())
# then, in a terminal: xxd -i model.tflite > model_data.h
```

- Adjust the size of the working area (tensor arena) by trial, then read the value actually used in the code (`arena_used_bytes()` of the interpreter).
- Orders of magnitude: an ESP32 board offers about 520 KB of RAM; aim for a model under 100 KB and a working area under 60 KB.
- **Mandatory consistency check:** the quantized model run on the PC and the one run in the simulator, fed with the same inputs, must give the same outputs (within quantization tolerance).

#### Feeding the Edge with realistic data: replaying the test set

Rather than adjusting sliders by hand, generate from Python a `test_data.h` file containing the test set (inputs and labels); the simulated node replays it and computes its own accuracy. This is a real functional measurement, reproducible by the jury.

```cpp
#define NS 500    // number of test samples
#define NF 3      // number of features
const float    X_TEST[NS][NF] PROGMEM = { /* generated by Python */ };
const uint8_t Y_TEST[NS]      PROGMEM = { /* generated by Python */ };

int ok = 0;
for (int i = 0; i < NS; i++) {
  float x[NF]; memcpy_P(x, X_TEST[i], sizeof(x));
  ok += (clf.predict(x) == pgm_read_byte(&Y_TEST[i]));
}
Serial.printf("Accuracy on the Edge: %.3f (N=%d)\n", (float)ok / NS, NS);
```

### F.7 Which measurements to make in simulation, and how reliable they are

| Metric | How to measure it in simulation | Label |
|---|---|---|
| Accuracy, recall, F1 on the Edge | Replay of the test set in the simulator; comparison with the result on PC. | [M] measured |
| Model size and Flash | Size of the model file and compilation output. | [M] measured |
| RAM | Compilation output (static memory) and working area used by TensorFlow Lite Micro. | [M] measured |
| Inference time (ms) | `micros()` around the call in the simulator; or measurement on PC then conversion from the number of operations and the 240 MHz frequency, with written assumptions. | [I] indicative |
| Round-trip latency | The Edge publishes, the Fog replies; the Edge measures the gap using its own clock only. At least 100 repetitions, mean and standard deviation. | [M] for the network and Fog part; [I] for the Edge |
| Volume of data transmitted | Message size × frequency, or the simulator's network capture. | [M] measured |
| Robustness | Deliberate stop of the broker (`docker stop`) or the Wi-Fi; observation of reconnection and lost messages. | [M] measured |
| Energy (mAh per day) | Calculation: active current × active time + sleep current × sleep time, from the ESP32 datasheets (cited references). | [E] estimated |
| Cost (DA) | Catalog price or quotation for hardware and infrastructure. | [E] estimated |

### F.8 Template for the "Limits of the simulation" box (to include in the report)

- **Assumptions:** what was simulated or replayed (sensors, network, load) and its source.
- **Labeling:** which measurements are [M], [I] or [E], and why.
- **Expected deviations:** how the results might differ on real hardware (inference time, energy, sensor noise, network quality).
- **Threats to validity:** synthetic dataset, limited repetitions, shared public broker, etc.
- **Moving to real hardware:** the steps to port the project to a real ESP32 (out of scope, but expected in the outlook).

### F.9 Common problems and solutions

| Symptom | Probable cause and solution |
|---|---|
| The MQTT connection fails | Client ID already in use: make it unique per team. Wrong port (1883 without TLS, 8883 with TLS). Public broker unavailable: try another one. |
| The simulated Wi-Fi takes a long time to connect | Use `WiFi.begin("Wokwi-GUEST", "", 6)` to fix channel 6. |
| The simulation is slow or seems frozen | Put a `delay(1)` in the loop, reduce the sampling frequency and limit serial monitor output. |
| The TinyML compilation is too long or runs out of memory | Reduce the model (fewer layers, fewer trees) or switch to VS Code with PlatformIO. |
| The TLS certificate is rejected | Provide the authority's certificate (`setCACert`). The `setInsecure()` option is tolerated only for a test, to be declared in the report. |
| The Fog receives nothing | Check the topic prefix, the ACL rights, the Docker network and the VM firewall. |
| The tunnel address changes at each launch | Put it in a configuration variable rather than in the code. |
