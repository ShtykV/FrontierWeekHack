"""Generate the mock HRM data (Dataverse contract) into growthpath/data/*.json.

Run: python -m growthpath.mockdata.build
All content is fictional (Contoso). Every primary key is make_id(table, slug).
"""

import json
from datetime import date

from growthpath.config import AS_OF_DATE, DATA_DIR
from growthpath.ids import lookup, make_id

IN_PROGRESS, ASSIGNED, COMPLETED, UNCOMPLETED = 108550000, 108550001, 108550005, 108550002
C, P, A, U = COMPLETED, IN_PROGRESS, ASSIGNED, UNCOMPLETED

# ---------------------------------------------------------------- names registry
NAMES: dict[str, dict[str, str]] = {}


def reg(table: str, items: dict[str, str]) -> None:
    NAMES.setdefault(table, {}).update(items)


def L(table: str, slug: str | None):
    """Lookup value for a registered record (None stays None)."""
    if slug is None:
        return None
    return lookup(table, slug, NAMES[table][slug])


def rec(table: str, slug: str, **fields) -> dict:
    return {f"{table}id": make_id(table, slug), "x_slug": slug, **fields}


def dt(iso: str | None):
    return f"{iso}T00:00:00Z" if iso else None


# ---------------------------------------------------------------- reference data
SCALE = "proficiency-1-5"
reg("sb_scale", {SCALE: "Proficiency 1-5"})
GRADE_NAMES = {1: "Novice", 2: "Beginner", 3: "Competent", 4: "Advanced", 5: "Expert"}
reg("sb_grade", {f"proficiency-{n}": f"{n} - {name}" for n, name in GRADE_NAMES.items()})

COMPETENCIES = {
    "backend-engineering": "Backend Engineering",
    "data-engineering": "Data Engineering",
    "quality-engineering": "Quality Engineering",
    "devops-and-cloud": "DevOps and Cloud",
    "security": "Security",
    "soft-skills": "Soft Skills",
}
reg("sb_competency", COMPETENCIES)

# skill slug -> (name, competency)
SKILLS = {
    "python": ("Python", "backend-engineering"),
    "api-design": ("API Design", "backend-engineering"),
    "system-design": ("System Design", "backend-engineering"),
    "distributed-systems": ("Distributed Systems", "backend-engineering"),
    "code-review": ("Code Review", "backend-engineering"),
    "sql": ("SQL", "data-engineering"),
    "data-modeling": ("Data Modeling", "data-engineering"),
    "etl-pipelines": ("ETL Pipelines", "data-engineering"),
    "spark": ("Apache Spark", "data-engineering"),
    "data-quality": ("Data Quality", "data-engineering"),
    "test-automation": ("Test Automation", "quality-engineering"),
    "performance-testing": ("Performance Testing", "quality-engineering"),
    "test-design": ("Test Design", "quality-engineering"),
    "docker": ("Docker", "devops-and-cloud"),
    "kubernetes": ("Kubernetes", "devops-and-cloud"),
    "terraform": ("Terraform", "devops-and-cloud"),
    "ci-cd": ("CI/CD", "devops-and-cloud"),
    "observability": ("Observability", "devops-and-cloud"),
    "cloud-azure": ("Azure Cloud", "devops-and-cloud"),
    "incident-response": ("Incident Response", "devops-and-cloud"),
    "cloud-security": ("Cloud Security", "security"),
    "secrets-management": ("Secrets Management", "security"),
    "threat-modeling": ("Threat Modeling", "security"),
    "mentoring": ("Mentoring", "soft-skills"),
    "communication": ("Communication", "soft-skills"),
}
reg("sb_skill", {k: v[0] for k, v in SKILLS.items()})

PROFILES = {
    "middle-backend-engineer": ("Middle Backend Engineer", "Builds and operates backend services with guidance on design."),
    "senior-backend-engineer": ("Senior Backend Engineer", "Owns the design of backend systems and mentors the team."),
    "qa-engineer": ("QA Engineer", "Designs and automates tests and guards release quality."),
    "data-engineer": ("Data Engineer", "Builds reliable data pipelines and models for analytics."),
    "devops-engineer": ("DevOps Engineer", "Runs the delivery pipeline, cloud platform and incident response."),
}
reg("sb_jobprofile", {k: v[0] for k, v in PROFILES.items()})

REQUIRED = {
    "middle-backend-engineer": {"python": 3, "api-design": 3, "system-design": 2, "distributed-systems": 2,
                                "code-review": 3, "sql": 3, "docker": 2, "ci-cd": 2, "communication": 3,
                                "mentoring": 1},
    "senior-backend-engineer": {"python": 4, "api-design": 4, "system-design": 4, "distributed-systems": 4,
                                "code-review": 4, "sql": 3, "observability": 3, "mentoring": 3,
                                "communication": 4},
    "qa-engineer": {"test-design": 4, "test-automation": 3, "performance-testing": 2, "python": 2, "sql": 2,
                    "ci-cd": 2, "data-quality": 2, "communication": 3},
    "data-engineer": {"sql": 4, "data-modeling": 3, "etl-pipelines": 3, "python": 3, "spark": 3,
                      "data-quality": 3, "cloud-azure": 2, "ci-cd": 2},
    "devops-engineer": {"docker": 4, "kubernetes": 4, "terraform": 3, "ci-cd": 4, "observability": 3,
                        "cloud-azure": 3, "cloud-security": 3, "incident-response": 3, "secrets-management": 2},
}

# slug -> (name, title, profile, target, manager, mentor, years, mentor capacity, timezone)
CONTACTS = {
    "maya-chen": ("Maya Chen", "Backend Engineer", "middle-backend-engineer", "senior-backend-engineer", "elena-rossi", None, 3, 0, "Europe/Warsaw"),
    "daniel-okafor": ("Daniel Okafor", "QA Engineer", "qa-engineer", "data-engineer", "priya-nair", None, 4, 0, "Europe/London"),
    "sofia-novak": ("Sofia Novak", "DevOps Engineer", "devops-engineer", None, "kenji-sato", None, 5, 0, "Europe/Prague"),
    "liam-park": ("Liam Park", "Principal Backend Engineer", "senior-backend-engineer", None, "elena-rossi", None, 9, 0, "America/New_York"),
    "elena-rossi": ("Elena Rossi", "Engineering Manager, Backend", "senior-backend-engineer", None, None, None, 8, 2, "Europe/Rome"),
    "omar-haddad": ("Omar Haddad", "Senior Backend Engineer", "senior-backend-engineer", None, "elena-rossi", None, 7, 1, "Europe/Warsaw"),
    "priya-nair": ("Priya Nair", "Lead Data Engineer", "data-engineer", None, None, None, 6, 1, "Asia/Kolkata"),
    "tomas-berg": ("Tomas Berg", "Data Engineer", "data-engineer", None, "priya-nair", "priya-nair", 2, 0, "Europe/Stockholm"),
    "ana-silva": ("Ana Silva", "QA Engineer", "qa-engineer", None, "priya-nair", None, 4, 1, "Europe/Lisbon"),
    "noah-weber": ("Noah Weber", "QA Engineer", "qa-engineer", None, "priya-nair", "ana-silva", 1, 0, "Europe/Berlin"),
    "kenji-sato": ("Kenji Sato", "DevOps Team Lead", "devops-engineer", None, None, None, 7, 1, "Asia/Tokyo"),
    "ines-costa": ("Ines Costa", "DevOps Engineer", "devops-engineer", None, "kenji-sato", "kenji-sato", 2, 0, "Europe/Lisbon"),
    "grace-adeyemi": ("Grace Adeyemi", "Backend Engineer", "middle-backend-engineer", "senior-backend-engineer", "elena-rossi", "omar-haddad", 3, 0, "Africa/Lagos"),
}
reg("contact", {k: v[0] for k, v in CONTACTS.items()})

ACTUAL = {
    "maya-chen": {"python": 4, "api-design": 3, "system-design": 2, "distributed-systems": 2, "code-review": 3,
                  "sql": 3, "docker": 2, "ci-cd": 2, "communication": 3, "mentoring": 1},
    "daniel-okafor": {"test-design": 4, "test-automation": 4, "performance-testing": 3, "python": 2, "sql": 2,
                      "data-modeling": 1, "ci-cd": 2, "data-quality": 2, "communication": 3},
    "sofia-novak": {"docker": 4, "kubernetes": 3, "terraform": 3, "ci-cd": 4, "observability": 2, "cloud-azure": 3,
                    "cloud-security": 2, "incident-response": 3, "secrets-management": 2},
    "liam-park": {**REQUIRED["senior-backend-engineer"], "system-design": 5, "distributed-systems": 5},
    "elena-rossi": {**REQUIRED["senior-backend-engineer"], "system-design": 4, "mentoring": 4},
    "omar-haddad": {**REQUIRED["senior-backend-engineer"], "system-design": 4, "observability": 2},
    "priya-nair": {**REQUIRED["data-engineer"], "sql": 5, "data-modeling": 4, "etl-pipelines": 4},
    "tomas-berg": {"sql": 3, "data-modeling": 2, "etl-pipelines": 2, "python": 3, "spark": 2, "data-quality": 2,
                   "ci-cd": 2},
    "ana-silva": {**REQUIRED["qa-engineer"], "test-automation": 4, "performance-testing": 3},
    "noah-weber": {"test-design": 2, "test-automation": 2, "python": 2, "sql": 1, "ci-cd": 1, "communication": 3},
    "kenji-sato": {**REQUIRED["devops-engineer"], "kubernetes": 5, "terraform": 4, "incident-response": 4},
    "ines-costa": {"docker": 3, "kubernetes": 2, "terraform": 2, "ci-cd": 3, "cloud-azure": 3, "cloud-security": 3,
                   "secrets-management": 2, "incident-response": 2},
    "grace-adeyemi": {"python": 3, "api-design": 3, "system-design": 2, "distributed-systems": 1, "code-review": 2,
                      "sql": 3, "docker": 3, "ci-cd": 2, "communication": 3, "mentoring": 1},
}

# ---------------------------------------------------------------- learning catalog
# slug -> (name, hours, skill taught, level reached, path, order, certificate template, module names)
COURSES = {
    "python-advanced": ("Python Advanced", 16, "python", 4, None, 0, None,
                        ("Concurrency and asyncio", "Packaging and typing", "Performance profiling")),
    "distributed-systems-fundamentals": ("Distributed Systems Fundamentals", 12, "distributed-systems", 3, "backend-architecture-path", 1, None,
                                         ("Consistency and consensus", "Messaging and queues", "Failure handling patterns")),
    "api-design-rest": ("REST API Design", 10, "api-design", 4, "backend-architecture-path", 2, None,
                        ("Resource modeling", "Versioning and compatibility", "API security and rate limits")),
    "system-design-basics": ("System Design Basics", 14, "system-design", 3, "backend-architecture-path", 3, None,
                             ("Requirements and capacity planning", "Scaling and caching", "Design review workshop")),
    "code-review-practices": ("Code Review Practices", 6, "code-review", 3, None, 0, None,
                              ("Giving useful feedback", "Reviewing for design", "Review automation")),
    "sql-for-analytics": ("SQL for Analytics", 12, "sql", 3, "data-engineering-path", 1, None,
                          ("Joins and aggregations", "Window functions", "Query plans basics")),
    "advanced-sql-performance": ("Advanced SQL Performance", 12, "sql", 4, "data-engineering-path", 2, None,
                                 ("Indexing strategies", "Partitioning", "Tuning slow queries")),
    "data-modeling-essentials": ("Data Modeling Essentials", 14, "data-modeling", 3, "data-engineering-path", 3, None,
                                 ("Normalization and keys", "Dimensional modeling", "Modeling for the lakehouse")),
    "spark-fundamentals": ("Spark Fundamentals", 16, "spark", 3, "data-engineering-path", 4, None,
                           ("DataFrames and transformations", "Joins and shuffles", "Spark job tuning")),
    "data-quality-testing": ("Data Quality Testing", 8, "data-quality", 3, None, 0, None,
                             ("Data contracts", "Validation rules", "Monitoring data drift")),
    "test-automation-with-pytest": ("Test Automation with pytest", 12, "test-automation", 3, "quality-engineering-path", 1, "test-automation-professional",
                                    ("Fixtures and parametrization", "API and UI test layers", "Flaky test hygiene")),
    "performance-testing-k6": ("Performance Testing with k6", 8, "performance-testing", 3, "quality-engineering-path", 2, None,
                               ("Load models", "Writing k6 scripts", "Reading the results")),
    "test-design-techniques": ("Test Design Techniques", 8, "test-design", 4, "quality-engineering-path", 3, None,
                               ("Equivalence and boundaries", "Risk-based testing", "Exploratory sessions")),
    "docker-essentials": ("Docker Essentials", 8, "docker", 3, "devops-reliability-path", 1, None,
                          ("Images and layers", "Networking and volumes", "Secure container builds")),
    "kubernetes-administration": ("Kubernetes Administration", 20, "kubernetes", 3, "devops-reliability-path", 2, "kubernetes-operator",
                                  ("Cluster architecture", "Workloads and scheduling", "Cluster operations and upgrades")),
    "terraform-infrastructure-as-code": ("Terraform Infrastructure as Code", 14, "terraform", 3, None, 0, "terraform-associate",
                                         ("Providers and state", "Modules", "Testing and pipelines for IaC")),
    "ci-cd-pipelines": ("CI/CD Pipelines", 10, "ci-cd", 3, "devops-reliability-path", 3, None,
                        ("Pipeline design", "Release strategies", "Pipeline security")),
    "observability-with-opentelemetry": ("Observability with OpenTelemetry", 10, "observability", 3, "devops-reliability-path", 4, "observability-engineer",
                                         ("Traces, metrics and logs", "Instrumenting services", "Alerting and SLOs")),
    "azure-cloud-fundamentals": ("Azure Cloud Fundamentals", 10, "cloud-azure", 3, None, 0, "contoso-cloud-practitioner",
                                 ("Core services", "Identity and networking", "Cost management")),
    "cloud-security-basics": ("Cloud Security Basics", 10, "cloud-security", 3, "cloud-security-path", 1, "cloud-security-associate",
                              ("Shared responsibility", "Identity and access", "Network and data protection")),
    "secrets-management": ("Secrets Management", 6, "secrets-management", 3, "cloud-security-path", 2, None,
                           ("Vault patterns", "Rotation and leasing", "Secrets in pipelines")),
    "threat-modeling-workshop": ("Threat Modeling Workshop", 8, "threat-modeling", 3, "cloud-security-path", 3, "secure-coding-practitioner",
                                 ("STRIDE basics", "Modeling a real service", "Mitigation planning")),
    "mentoring-skills": ("Mentoring Skills", 8, "mentoring", 3, None, 0, None,
                         ("Setting goals together", "Coaching conversations", "Giving feedback")),
    "effective-communication": ("Effective Communication", 6, "communication", 3, None, 0, None,
                                ("Writing for engineers", "Presenting technical ideas", "Handling disagreement")),
    "incident-response-playbook": ("Incident Response Playbook", 8, "incident-response", 3, None, 0, "incident-commander",
                                   ("On-call fundamentals", "Running an incident", "Blameless postmortems")),
}
reg("sb_learningcoursetemplate", {k: v[0] for k, v in COURSES.items()})

PATHS = {
    "backend-architecture-path": ("Backend Architecture Path", "From distributed systems to system design for backend engineers."),
    "data-engineering-path": ("Data Engineering Path", "SQL, data modeling and Spark for engineers moving into data."),
    "quality-engineering-path": ("Quality Engineering Path", "Test automation, performance and test design."),
    "devops-reliability-path": ("DevOps Reliability Path", "Containers, Kubernetes, delivery pipelines and observability."),
    "cloud-security-path": ("Cloud Security Path", "Security basics, secrets and threat modeling for cloud teams."),
}
reg("sb_learningpathtemplate", {k: v[0] for k, v in PATHS.items()})

ISSUERS = {
    "contoso-cloud-institute": "Contoso Cloud Institute",
    "woodgrove-certification-board": "Woodgrove Certification Board",
}
reg("sb_issuingorganization", ISSUERS)
# slug -> (name, issuer, validity months or None for perpetual)
CERT_TEMPLATES = {
    "cloud-security-associate": ("Cloud Security Associate", "contoso-cloud-institute", 24),
    "kubernetes-operator": ("Kubernetes Operator", "contoso-cloud-institute", 24),
    "terraform-associate": ("Terraform Associate", "woodgrove-certification-board", 24),
    "contoso-cloud-practitioner": ("Contoso Cloud Practitioner", "contoso-cloud-institute", 24),
    "data-engineering-professional": ("Data Engineering Professional", "woodgrove-certification-board", 36),
    "sql-expert": ("SQL Expert", "woodgrove-certification-board", None),
    "test-automation-professional": ("Test Automation Professional", "woodgrove-certification-board", 24),
    "secure-coding-practitioner": ("Secure Coding Practitioner", "woodgrove-certification-board", None),
    "system-design-professional": ("System Design Professional", "contoso-cloud-institute", 36),
    "agile-delivery-lead": ("Agile Delivery Lead", "woodgrove-certification-board", 36),
    "observability-engineer": ("Observability Engineer", "contoso-cloud-institute", 24),
    "incident-commander": ("Incident Commander", "contoso-cloud-institute", 24),
}
reg("sb_certificatetemplate", {k: v[0] for k, v in CERT_TEMPLATES.items()})

# (contact, template, issued, expires or None)
CERTIFICATES = [
    ("sofia-novak", "cloud-security-associate", "2024-12-28", "2026-12-28"),
    ("sofia-novak", "kubernetes-operator", "2024-10-15", "2026-10-15"),
    ("sofia-novak", "contoso-cloud-practitioner", "2025-03-01", "2027-03-01"),
    ("ines-costa", "cloud-security-associate", "2024-12-15", "2026-12-15"),
    ("kenji-sato", "terraform-associate", "2025-01-20", "2027-01-20"),
    ("kenji-sato", "kubernetes-operator", "2025-09-10", "2027-09-10"),
    ("grace-adeyemi", "contoso-cloud-practitioner", "2025-01-31", "2027-01-31"),
    ("priya-nair", "data-engineering-professional", "2025-06-01", "2028-06-01"),
    ("omar-haddad", "system-design-professional", "2025-05-12", "2028-05-12"),
    ("ana-silva", "test-automation-professional", "2025-02-14", "2027-02-14"),
    ("maya-chen", "secure-coding-practitioner", "2025-08-20", None),
]

CERT_REQUIREMENTS = {
    "middle-backend-engineer": [],
    "senior-backend-engineer": ["system-design-professional"],
    "qa-engineer": ["test-automation-professional"],
    "data-engineer": ["data-engineering-professional"],
    "devops-engineer": ["cloud-security-associate", "kubernetes-operator"],
}

# contact -> [(course, status, progress, completed on, deadline)]
HISTORY = {
    "maya-chen": [("python-advanced", C, 100, "2026-05-20", "2026-06-30"),
                  ("distributed-systems-fundamentals", P, 40, None, "2027-01-31"),
                  ("effective-communication", C, 100, "2026-02-12", "2026-03-31")],
    "daniel-okafor": [("test-automation-with-pytest", C, 100, "2026-03-18", "2026-04-30"),
                      ("test-design-techniques", C, 100, "2026-07-02", "2026-08-15"),
                      ("performance-testing-k6", C, 100, "2026-09-10", "2026-10-31")],
    "sofia-novak": [("docker-essentials", C, 100, "2026-01-22", "2026-03-01"),
                    ("kubernetes-administration", C, 100, "2024-10-01", "2024-11-30"),
                    ("cloud-security-basics", C, 100, "2024-12-10", "2025-01-15"),
                    ("observability-with-opentelemetry", P, 60, None, "2027-01-15")],
    "liam-park": [("mentoring-skills", C, 100, "2026-04-04", "2026-05-31"),
                  ("observability-with-opentelemetry", C, 100, "2026-08-21", "2026-09-30")],
    "elena-rossi": [("mentoring-skills", C, 100, "2026-01-30", "2026-03-15"),
                    ("effective-communication", C, 100, "2025-11-14", "2025-12-31")],
    "omar-haddad": [("system-design-basics", C, 100, "2026-02-27", "2026-03-31"),
                    ("code-review-practices", C, 100, "2026-06-12", "2026-07-31"),
                    ("mentoring-skills", P, 70, None, "2026-12-31")],
    "priya-nair": [("advanced-sql-performance", C, 100, "2026-03-05", "2026-04-15"),
                   ("data-modeling-essentials", C, 100, "2025-12-18", "2026-01-31")],
    "tomas-berg": [("sql-for-analytics", C, 100, "2026-06-25", "2026-07-31"),
                   ("spark-fundamentals", P, 30, None, "2026-11-15"),
                   ("data-quality-testing", A, 0, None, "2027-01-31")],
    "ana-silva": [("test-automation-with-pytest", C, 100, "2025-10-09", "2025-11-30"),
                  ("performance-testing-k6", C, 100, "2026-04-22", "2026-05-31")],
    "noah-weber": [("test-design-techniques", P, 50, None, "2026-12-31"),
                   ("ci-cd-pipelines", U, 10, None, "2026-09-30")],
    "kenji-sato": [("terraform-infrastructure-as-code", C, 100, "2025-01-10", "2025-02-28"),
                   ("incident-response-playbook", C, 100, "2026-05-07", "2026-06-30")],
    "ines-costa": [("cloud-security-basics", C, 100, "2024-12-05", "2025-01-31"),
                   ("docker-essentials", C, 100, "2026-03-27", "2026-04-30"),
                   ("kubernetes-administration", P, 35, None, "2026-11-30")],
    "grace-adeyemi": [("api-design-rest", C, 100, "2026-07-15", "2026-08-31"),
                      ("code-review-practices", C, 100, "2026-09-18", "2026-10-31"),
                      ("azure-cloud-fundamentals", C, 100, "2025-01-20", "2025-02-28")],
}
# (contact, path, status, progress, completed on, deadline)
PATH_HISTORY = [("grace-adeyemi", "backend-architecture-path", P, 33, None, "2027-02-28"),
                ("tomas-berg", "data-engineering-path", P, 25, None, "2027-03-31"),
                ("ines-costa", "devops-reliability-path", P, 30, None, "2027-03-31"),
                ("ana-silva", "quality-engineering-path", C, 100, "2026-07-30", "2026-08-31")]

METHODS = {
    "internal-course": "Internal course", "learning-path": "Learning path", "external-course": "External course",
    "mentoring": "Mentoring", "certification": "Certification", "on-the-job-project": "On-the-job project",
}
reg("sb_developmentmethod", METHODS)
OBJECTIVES = {"promotion": "Promotion", "role-change": "Role change", "onboarding": "Onboarding",
              "certification-renewal": "Certification renewal"}
reg("sb_idpobjective", OBJECTIVES)

IDP_OBJECTIVE = {"middle-backend-engineer": "promotion", "senior-backend-engineer": "role-change",
                 "qa-engineer": "role-change", "data-engineer": "promotion",
                 "devops-engineer": "certification-renewal"}
# profile -> [(name, method, duration days, start offset days, required)]
IDP_ITEMS = {
    "middle-backend-engineer": [("Quarterly development check-in with manager", "on-the-job-project", 90, 0, True),
                                ("Lead one design review for a team service", "on-the-job-project", 30, 30, False)],
    "senior-backend-engineer": [("Quarterly development check-in with manager", "on-the-job-project", 90, 0, True),
                                ("Mentor one engineer for a quarter", "mentoring", 90, 0, False)],
    "qa-engineer": [("Quarterly development check-in with manager", "on-the-job-project", 90, 0, True),
                    ("Release quality review with the team", "on-the-job-project", 30, 45, True)],
    "data-engineer": [("Quarterly development check-in with manager", "on-the-job-project", 90, 0, True),
                      ("Data quality improvement project", "on-the-job-project", 45, 30, False)],
    "devops-engineer": [("Quarterly development check-in with manager", "on-the-job-project", 90, 0, True),
                        ("Renew expiring certifications", "certification", 60, 0, True),
                        ("Run one incident game day", "on-the-job-project", 14, 45, False)],
}

# skill -> (level 3 course, level 4 course)
EXTERNAL = {
    "python": ("Python Patterns for Services", "Production Python Masterclass"),
    "api-design": ("Designing Web APIs", "API Governance at Scale"),
    "system-design": ("System Design Foundations", "Designing Large-Scale Systems"),
    "distributed-systems": ("Distributed Systems in Practice", "Consensus and Replication Deep Dive"),
    "code-review": ("Effective Code Reviews", "Engineering Standards and Review Culture"),
    "sql": ("SQL Fundamentals Bootcamp", "Advanced SQL and Query Optimization"),
    "data-modeling": ("Practical Data Modeling", "Dimensional Modeling for Lakehouses"),
    "etl-pipelines": ("Building ETL Pipelines with Azure Data Factory", "Streaming and Batch Pipelines Masterclass"),
    "spark": ("Spark for Data Engineers", "Optimizing Spark at Scale"),
    "data-quality": ("Data Quality in Pipelines", "Data Contracts and Observability"),
    "test-automation": ("Test Automation Foundations", "Scalable Test Frameworks"),
    "performance-testing": ("Load Testing Essentials", "Performance Engineering Workshop"),
    "test-design": ("Test Design Basics", "Risk-Based Testing in Depth"),
    "docker": ("Containers from Scratch", "Container Security and Optimization"),
    "kubernetes": ("Kubernetes for Operators", "Kubernetes Troubleshooting Lab"),
    "terraform": ("Infrastructure as Code with Terraform", "Terraform Modules and Governance"),
    "ci-cd": ("Delivery Pipelines Basics", "Progressive Delivery and Release Engineering"),
    "observability": ("Observability Foundations", "SLOs and Alerting Design"),
    "cloud-azure": ("Azure Fundamentals Workshop", "Azure Architecture Patterns"),
    "incident-response": ("On-Call Essentials", "Incident Command Simulation"),
    "cloud-security": ("Cloud Security Fundamentals", "Cloud Security Architecture"),
    "secrets-management": ("Managing Secrets in the Cloud", "Zero-Trust Secrets Workshop"),
    "threat-modeling": ("Threat Modeling for Developers", "Advanced Threat Modeling Lab"),
    "mentoring": ("Becoming a Great Mentor", "Coaching Technical Teams"),
    "communication": ("Communication for Engineers", "Influence Without Authority"),
}
PROVIDERS = ["Northwind Academy", "Fabrikam Learning", "Tailspin Skills"]


# ---------------------------------------------------------------- table builders
def build() -> dict[str, list]:
    t: dict[str, list] = {}

    def grade(n):
        return L("sb_grade", f"proficiency-{n}")

    scale = L("sb_scale", SCALE)

    t["sb_scale"] = [rec("sb_scale", SCALE, sb_name="Proficiency 1-5", sb_minvalue=1, sb_maxvalue=5)]
    t["sb_grade"] = [rec("sb_grade", f"proficiency-{n}", sb_name=f"{n} - {name}", sb_value=n, sb_scaleid=scale)
                     for n, name in GRADE_NAMES.items()]
    t["sb_competency"] = [rec("sb_competency", k, sb_name=v, sb_description=f"{v} skills at Contoso.")
                          for k, v in COMPETENCIES.items()]
    t["sb_skill"] = [rec("sb_skill", k, sb_name=n, sb_description=f"{n} proficiency for Contoso engineers.",
                         sb_competencyid=L("sb_competency", c), sb_scaleid=scale)
                     for k, (n, c) in SKILLS.items()]
    t["sb_jobprofile"] = [rec("sb_jobprofile", k, sb_name=n, sb_workhoursperweek=40, sb_areasofresponsibility=d)
                          for k, (n, d) in PROFILES.items()]

    t["contact"] = []
    for k, (name, title, prof, target, mgr, mentor, years, cap, tz) in CONTACTS.items():
        t["contact"].append(rec(
            "contact", k, fullname=name, jobtitle=title, sb_jobprofileid=L("sb_jobprofile", prof),
            sb_administrativemanagerid=L("contact", mgr), sb_functionalmanagerid=L("contact", mgr),
            sb_mentorid=L("contact", mentor), sb_employmentdurationyears=years,
            x_targetjobprofileid=L("sb_jobprofile", target), x_mentorcapacity=cap, x_timezone=tz))

    levels = []
    for prof, req in REQUIRED.items():
        for s, n in req.items():
            levels.append(rec("sb_skilllevel", f"req--{prof}--{s}", sb_skillid=L("sb_skill", s),
                              sb_jobprofileid=L("sb_jobprofile", prof), sb_requiredgradeid=grade(n)))
    for c, acts in ACTUAL.items():
        for s, n in acts.items():
            levels.append(rec("sb_skilllevel", f"act--{c}--{s}", sb_skillid=L("sb_skill", s),
                              sb_employeeid=L("contact", c), sb_actualgradeid=grade(n)))
    path_skills: dict[str, dict[str, int]] = {}
    for cs, (_, _, s, n, path, *_rest) in COURSES.items():
        levels.append(rec("sb_skilllevel", f"course--{cs}--{s}", sb_skillid=L("sb_skill", s),
                          sb_learningcoursetemplateid=L("sb_learningcoursetemplate", cs),
                          sb_requiredgradeid=grade(n)))
        if path:
            sk = path_skills.setdefault(path, {})
            sk[s] = max(n, sk.get(s, 0))
    for p, sk in path_skills.items():
        for s, n in sk.items():
            levels.append(rec("sb_skilllevel", f"path--{p}--{s}", sb_skillid=L("sb_skill", s),
                              sb_learningpathtemplateid=L("sb_learningpathtemplate", p),
                              sb_requiredgradeid=grade(n)))
    t["sb_skilllevel"] = levels

    t["sb_issuingorganization"] = [rec("sb_issuingorganization", k, sb_name=v) for k, v in ISSUERS.items()]
    t["sb_certificatetemplate"] = [
        rec("sb_certificatetemplate", k, sb_name=n, sb_issuedbyid=L("sb_issuingorganization", i),
            sb_validityperiodmonth=m, sb_perpetual=m is None) for k, (n, i, m) in CERT_TEMPLATES.items()]

    t["sb_learningpathtemplate"] = []
    for p, (name, desc) in PATHS.items():
        members = [v for v in COURSES.values() if v[4] == p]
        cert = next((v[6] for v in members if v[6]), None)
        t["sb_learningpathtemplate"].append(rec(
            "sb_learningpathtemplate", p, sb_name=name, sb_description=desc,
            sb_duration=sum(v[1] * 60 for v in members), sb_coursessequencing=True,
            sb_averagerating=4.2 + (len(p) % 5) / 10, sb_certificatetemplateid=L("sb_certificatetemplate", cert),
            sb_ispublic=True))
    t["sb_learningcoursetemplate"], t["sb_learningmoduletemplate"] = [], []
    for k, (name, hours, s, n, path, order, cert, modules) in COURSES.items():
        t["sb_learningcoursetemplate"].append(rec(
            "sb_learningcoursetemplate", k, sb_name=name,
            sb_description=f"{name}: {', '.join(m.lower() for m in modules)}. Reaches level {n} in {SKILLS[s][0]}.",
            sb_learningpathtemplateid=L("sb_learningpathtemplate", path), sb_duration=hours * 60,
            sb_order=order, sb_modulessequencing=True, sb_averagerating=4.0 + (hours % 10) / 10,
            sb_certificatetemplateid=L("sb_certificatetemplate", cert)))
        for i, m in enumerate(modules, 1):
            code = (3, 1, 2)[i - 1]  # Video, SCORM, Quiz
            t["sb_learningmoduletemplate"].append(rec(
                "sb_learningmoduletemplate", f"{k}--m{i}", sb_name=m, sb_description=f"{m} in {name}.",
                sb_learningcoursetemplateid=L("sb_learningcoursetemplate", k), sb_duration=hours * 20,
                sb_order=i, sb_coursetypecode=code, sb_passingpercent=80 if code == 2 else None))
    reg("sb_learningmoduletemplate", {r["x_slug"]: r["sb_name"] for r in t["sb_learningmoduletemplate"]})

    t["sb_learningcourse"], t["sb_module"], t["sb_learningpath"] = [], [], []
    for c, rows in HISTORY.items():
        for course, status, prog, done, deadline in rows:
            slug = f"{c}--{course}"
            name = COURSES[course][0]
            overdue = status != C and date.fromisoformat(deadline) < AS_OF_DATE
            reg("sb_learningcourse", {slug: name})
            t["sb_learningcourse"].append(rec(
                "sb_learningcourse", slug, sb_name=name, sb_employeeid=L("contact", c),
                sb_learningcoursetemplateid=L("sb_learningcoursetemplate", course), statuscode=status,
                sb_progresspercentage=prog, sb_completiondate=dt(done), sb_result=92 if status == C else None,
                sb_enddate=dt(deadline), sb_isexpired=overdue,
                sb_selfassigned=course in ("effective-communication", "mentoring-skills")))
            mods = COURSES[course][7]
            cut = round(prog * len(mods) / 100)
            for i, m in enumerate(mods):
                if status == P:
                    ms = C if i < cut else (P if i == cut else A)
                else:
                    ms = status
                t["sb_module"].append(rec(
                    "sb_module", f"{slug}--m{i + 1}", sb_name=m, sb_employeeid=L("contact", c),
                    sb_learningcourseid=L("sb_learningcourse", slug),
                    sb_learningmoduletemplateid=L("sb_learningmoduletemplate", f"{course}--m{i + 1}"),
                    statuscode=ms, sb_progresspercentage=100 if ms == C else 0,
                    sb_isexpired=overdue and ms != C))
    for c, p, status, prog, done, deadline in PATH_HISTORY:
        t["sb_learningpath"].append(rec(
            "sb_learningpath", f"{c}--{p}", sb_name=PATHS[p][0], sb_employeeid=L("contact", c),
            sb_learningpathtemplateid=L("sb_learningpathtemplate", p), statuscode=status,
            sb_progresspercentage=prog, sb_completiondate=dt(done), sb_enddate=dt(deadline),
            sb_isexpired=status != C and date.fromisoformat(deadline) < AS_OF_DATE, sb_selfassigned=False))

    t["sb_certificate"] = []
    for c, tpl, issued, expires in CERTIFICATES:
        name, issuer, _ = CERT_TEMPLATES[tpl]
        t["sb_certificate"].append(rec(
            "sb_certificate", f"{c}--{tpl}", sb_name=name, sb_contactid=L("contact", c),
            sb_certificatetemplateid=L("sb_certificatetemplate", tpl),
            sb_issuedbyid=L("sb_issuingorganization", issuer), sb_dateofissue=dt(issued),
            sb_expirationdate=dt(expires), sb_perpetual=expires is None, sb_learningcourseid=None,
            statuscode=1))

    t["sb_developmentmethod"] = [rec("sb_developmentmethod", k, sb_name=v) for k, v in METHODS.items()]
    t["sb_idpobjective"] = [rec("sb_idpobjective", k, sb_name=v) for k, v in OBJECTIVES.items()]
    t["sb_individualdevelopmentplantemplate"], t["sb_individualdevelopmentplanitemtemplate"] = [], []
    for prof, (pname, _) in PROFILES.items():
        slug = f"{prof}-idp"
        reg("sb_individualdevelopmentplantemplate", {slug: f"{pname} development plan"})
        t["sb_individualdevelopmentplantemplate"].append(rec(
            "sb_individualdevelopmentplantemplate", slug, sb_name=f"{pname} development plan",
            sb_jobprofileid=L("sb_jobprofile", prof), sb_idpobjectiveid=L("sb_idpobjective", IDP_OBJECTIVE[prof])))
        for i, (name, method, days, offset, req) in enumerate(IDP_ITEMS[prof], 1):
            t["sb_individualdevelopmentplanitemtemplate"].append(rec(
                "sb_individualdevelopmentplanitemtemplate", f"{slug}--i{i}", sb_name=name,
                sb_idptemplateid=L("sb_individualdevelopmentplantemplate", slug),
                sb_developmentmethodid=L("sb_developmentmethod", method), sb_durationdays=days,
                sb_startdateoffsetdays=offset, sb_isrequired=req))
    t["sb_individualdevelopmentplan"] = []
    t["sb_individualdevelopmentplanitem"] = []

    t["x_external_catalog"] = []
    i = 0
    for s, titles in EXTERNAL.items():
        for j, title in enumerate(titles):
            slug = f"ext-{s}-{j + 1}"
            t["x_external_catalog"].append({
                "x_externalcourseid": make_id("x_external_catalog", slug), "x_slug": slug, "title": title,
                "provider": PROVIDERS[i % 3],
                "skill_slugs": [s] + (["data-modeling"] if s == "etl-pipelines" and j == 1 else []),
                "level": 3 + j, "duration_hours": 8 + 4 * ((i % 4) + j),
                "cost_usd": 149 + 50 * ((i % 5) + 2 * j),
                "url": f"https://example.com/catalog/{s}-{j + 1}"})
            i += 1
    t["x_certification_requirements"] = [
        {"x_certification_requirementsid": make_id("x_certification_requirements", f"{prof}-certs"),
         "x_slug": f"{prof}-certs", "sb_jobprofileid": L("sb_jobprofile", prof),
         "certificate_templates": [L("sb_certificatetemplate", c) for c in cs]}
        for prof, cs in CERT_REQUIREMENTS.items()]
    return t


def main() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    tables = build()
    for name, rows in tables.items():
        (DATA_DIR / f"{name}.json").write_text(
            json.dumps(rows, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {len(tables)} files to {DATA_DIR}")


if __name__ == "__main__":
    main()
