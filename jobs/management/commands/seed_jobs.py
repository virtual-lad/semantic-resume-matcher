"""
Populate the database (and Qdrant) with a diverse set of sample jobs.

Re-running the command wipes existing jobs first, so it's idempotent.
The diversity matters: with ~45 jobs spanning software (backend, frontend,
data, ML, DevOps, mobile, design) AND non-tech roles (healthcare,
education, finance, marketing, trades, hospitality, logistics, legal),
the semantic-clustering behaviour of embeddings becomes very visible
in the match results - a "Python backend" query won't accidentally
surface a nurse posting.
"""

from __future__ import annotations

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import transaction

from jobs.models import Job
from services import qdrant_service


SAMPLE_JOBS = [
    # --- Backend / web ---
    {
        "title": "Backend Engineer (Django)",
        "company": "Northwind Software",
        "location": "Remote",
        "salary": 85000,
        "required_skills": "Python, Django, PostgreSQL, REST APIs, Celery, Docker",
        "description": (
            "Build and maintain server-side services for our analytics platform. "
            "You'll design REST APIs, model data in PostgreSQL, and own background "
            "job pipelines. Strong Django experience required."
        ),
    },
    {
        "title": "Senior Python Engineer",
        "company": "Halcyon Labs",
        "location": "Berlin",
        "salary": 105000,
        "required_skills": "Python, FastAPI, asyncio, PostgreSQL, Kafka",
        "description": (
            "Lead the design of high-throughput Python services backed by Kafka. "
            "We value clean code, observability, and a pragmatic approach to "
            "asynchronous programming."
        ),
    },
    {
        "title": "Node.js Backend Developer",
        "company": "BrightWave",
        "location": "Lisbon",
        "salary": 70000,
        "required_skills": "Node.js, TypeScript, Express, MongoDB, Redis",
        "description": (
            "Develop and maintain server-side APIs for our e-commerce backend. "
            "Comfortable with TypeScript, schema design in MongoDB, and Redis-backed caching."
        ),
    },
    {
        "title": "Go Microservices Engineer",
        "company": "Vector Systems",
        "location": "Remote (EU)",
        "salary": 95000,
        "required_skills": "Go, gRPC, Kubernetes, PostgreSQL",
        "description": (
            "Own a fleet of Go microservices that power our routing layer. "
            "Expect heavy use of gRPC, well-tested code, and ownership of "
            "Kubernetes manifests."
        ),
    },
    {
        "title": "Ruby on Rails Developer",
        "company": "Pebble & Co.",
        "location": "London",
        "salary": 75000,
        "required_skills": "Ruby, Rails, PostgreSQL, Sidekiq, RSpec",
        "description": (
            "Maintain and extend our long-lived Rails monolith. You'll write "
            "clean ActiveRecord code, design background jobs in Sidekiq, and "
            "champion test coverage with RSpec."
        ),
    },

    # --- Frontend ---
    {
        "title": "Frontend Engineer (React)",
        "company": "Lumen Studio",
        "location": "Remote",
        "salary": 80000,
        "required_skills": "React, TypeScript, Next.js, CSS, Tailwind",
        "description": (
            "Craft delightful, accessible UIs in React and Next.js. We care "
            "deeply about design polish, animation, and a fast feedback loop."
        ),
    },
    {
        "title": "Vue.js Developer",
        "company": "Zenith Digital",
        "location": "Amsterdam",
        "salary": 72000,
        "required_skills": "Vue 3, Pinia, TypeScript, Vite",
        "description": (
            "Build modular Vue 3 components for our SaaS dashboard. Solid "
            "TypeScript skills and an eye for component reuse expected."
        ),
    },
    {
        "title": "Full-stack Engineer (Django + React)",
        "company": "Greenline",
        "location": "Remote",
        "salary": 92000,
        "required_skills": "Django, React, PostgreSQL, REST, AWS",
        "description": (
            "Own features end-to-end: Django models and APIs on the backend, "
            "React components on the frontend. We deploy to AWS via ECS."
        ),
    },

    # --- Data / ML ---
    {
        "title": "Data Scientist",
        "company": "Atlas Analytics",
        "location": "Remote",
        "salary": 110000,
        "required_skills": "Python, pandas, scikit-learn, SQL, statistics",
        "description": (
            "Design experiments, build models, and tell stories with data. "
            "Strong statistics background and fluency in pandas/SQL required."
        ),
    },
    {
        "title": "Machine Learning Engineer",
        "company": "Helios AI",
        "location": "San Francisco",
        "salary": 165000,
        "required_skills": "PyTorch, Transformers, MLOps, Python, GPUs",
        "description": (
            "Train and deploy transformer-based models for NLP workloads. "
            "Comfortable with PyTorch, distributed training, and shipping "
            "models to production."
        ),
    },
    {
        "title": "NLP Research Engineer",
        "company": "Solstice Research",
        "location": "Toronto",
        "salary": 140000,
        "required_skills": "NLP, embeddings, vector search, Python, HuggingFace",
        "description": (
            "Research and ship semantic search, retrieval, and embedding-based "
            "ranking systems. Familiarity with vector databases like Qdrant or "
            "Pinecone is a plus."
        ),
    },
    {
        "title": "Data Engineer",
        "company": "Riverstone",
        "location": "Remote",
        "salary": 100000,
        "required_skills": "Airflow, dbt, BigQuery, Python, SQL",
        "description": (
            "Build robust ETL pipelines feeding our analytics warehouse. "
            "Strong SQL, Airflow, and dbt experience expected."
        ),
    },
    {
        "title": "Analytics Engineer",
        "company": "Nimbus",
        "location": "Remote",
        "salary": 90000,
        "required_skills": "dbt, Snowflake, SQL, Looker",
        "description": (
            "Model business data into clean analytic tables using dbt. "
            "You sit between data engineering and business stakeholders."
        ),
    },

    # --- DevOps / infra ---
    {
        "title": "DevOps Engineer",
        "company": "Tectonic",
        "location": "Remote",
        "salary": 105000,
        "required_skills": "Kubernetes, Terraform, AWS, CI/CD, observability",
        "description": (
            "Own our infrastructure: Kubernetes on AWS, Terraform-managed. "
            "Improve developer experience with great CI/CD pipelines."
        ),
    },
    {
        "title": "Site Reliability Engineer",
        "company": "Quanta",
        "location": "Remote",
        "salary": 130000,
        "required_skills": "Linux, Prometheus, Grafana, incident response, Python",
        "description": (
            "Keep production healthy. Improve SLOs, write runbooks, and "
            "automate toil. Comfortable on call, calm under pressure."
        ),
    },
    {
        "title": "Cloud Security Engineer",
        "company": "Ironhill",
        "location": "Remote",
        "salary": 125000,
        "required_skills": "AWS, IAM, threat modelling, Python, security audits",
        "description": (
            "Secure our AWS footprint. Lead IAM hygiene, threat modelling "
            "for new services, and incident response drills."
        ),
    },

    # --- Mobile ---
    {
        "title": "iOS Developer",
        "company": "Pearwood",
        "location": "Remote",
        "salary": 95000,
        "required_skills": "Swift, SwiftUI, Combine, iOS frameworks",
        "description": (
            "Build a polished native iOS app in Swift/SwiftUI. Performance, "
            "accessibility, and animation matter."
        ),
    },
    {
        "title": "Android Engineer",
        "company": "Cobalt Apps",
        "location": "Berlin",
        "salary": 88000,
        "required_skills": "Kotlin, Jetpack Compose, Coroutines, Android Studio",
        "description": (
            "Lead Android development for our consumer app. Strong Kotlin "
            "skills and Jetpack Compose experience expected."
        ),
    },
    {
        "title": "Flutter Developer",
        "company": "Mirage Mobile",
        "location": "Remote",
        "salary": 78000,
        "required_skills": "Flutter, Dart, Firebase, mobile UX",
        "description": (
            "Ship cross-platform mobile apps with Flutter. Comfortable with "
            "Firebase integration and platform-specific tweaks."
        ),
    },

    # --- Design / product ---
    {
        "title": "Product Designer",
        "company": "Northstar",
        "location": "Remote",
        "salary": 85000,
        "required_skills": "Figma, user research, design systems, prototyping",
        "description": (
            "Drive end-to-end product design: research, wireframes, polished "
            "Figma prototypes, and ongoing design-system stewardship."
        ),
    },
    {
        "title": "UX Researcher",
        "company": "Cardinal",
        "location": "Remote",
        "salary": 80000,
        "required_skills": "User interviews, qualitative research, surveys, synthesis",
        "description": (
            "Plan and run user-research studies. Synthesize findings into "
            "clear narratives that change roadmaps."
        ),
    },

    # --- QA / Test ---
    {
        "title": "QA Automation Engineer",
        "company": "Beacon",
        "location": "Remote",
        "salary": 72000,
        "required_skills": "Playwright, Python, CI integration, test design",
        "description": (
            "Design and own end-to-end browser tests in Playwright. "
            "Integrate test suites with CI and partner closely with developers."
        ),
    },

    # --- Misc / niche to broaden the space ---
    {
        "title": "Technical Writer",
        "company": "Marigold",
        "location": "Remote",
        "salary": 65000,
        "required_skills": "Technical writing, API docs, Markdown, developer empathy",
        "description": (
            "Own developer-facing docs for our APIs. Comfortable reading "
            "code and producing crystal-clear tutorials."
        ),
    },
    {
        "title": "Engineering Manager",
        "company": "Lyrebird",
        "location": "Remote",
        "salary": 145000,
        "required_skills": "Team leadership, hiring, mentoring, project planning",
        "description": (
            "Manage a team of 6 backend engineers. Hire, mentor, and "
            "remove blockers. Strong technical background expected."
        ),
    },
    {
        "title": "Database Administrator (Postgres)",
        "company": "Strata",
        "location": "Remote",
        "salary": 100000,
        "required_skills": "PostgreSQL, query optimisation, replication, backups",
        "description": (
            "Keep our Postgres fleet fast and durable. Tune queries, "
            "design indexes, and own backup/restore procedures."
        ),
    },

    # --- Healthcare ---
    {
        "title": "Registered Nurse",
        "company": "Cedarwood Hospital",
        "location": "Manchester",
        "salary": 45000,
        "required_skills": "Patient care, IV administration, EHR systems, triage, BLS certification",
        "description": (
            "Provide direct patient care on a busy medical-surgical floor. "
            "Administer medications, monitor vitals, document in the electronic "
            "health record, and coordinate with physicians on care plans."
        ),
    },
    {
        "title": "Clinical Pharmacist",
        "company": "Greenfield Pharmacy",
        "location": "Birmingham",
        "salary": 62000,
        "required_skills": "Pharmacology, prescription review, patient counselling, drug interactions",
        "description": (
            "Dispense prescriptions, counsel patients on safe medication use, "
            "and flag potential drug interactions. Liaise with prescribers when "
            "clarification is needed."
        ),
    },
    {
        "title": "Physiotherapist",
        "company": "Active Recovery Clinic",
        "location": "Leeds",
        "salary": 42000,
        "required_skills": "Musculoskeletal assessment, rehabilitation, manual therapy, exercise prescription",
        "description": (
            "Assess and treat patients recovering from injury or surgery. "
            "Design progressive rehab plans, deliver hands-on therapy, and "
            "track outcomes."
        ),
    },

    # --- Education ---
    {
        "title": "High School Mathematics Teacher",
        "company": "Riverside Secondary School",
        "location": "Bristol",
        "salary": 38000,
        "required_skills": "Algebra, geometry, calculus, lesson planning, classroom management",
        "description": (
            "Teach mathematics to students aged 14-18. Plan engaging lessons, "
            "assess progress, and support students preparing for end-of-year "
            "examinations."
        ),
    },
    {
        "title": "ESL Teacher",
        "company": "Lingua Academy",
        "location": "Madrid",
        "salary": 28000,
        "required_skills": "TEFL/CELTA, lesson planning, conversational English, assessment",
        "description": (
            "Teach English as a second language to adult learners across "
            "beginner to advanced levels. Build curriculum, run conversation "
            "classes, and track learner progress."
        ),
    },

    # --- Finance / Accounting ---
    {
        "title": "Staff Accountant",
        "company": "Hartwell & Co.",
        "location": "Dublin",
        "salary": 50000,
        "required_skills": "Bookkeeping, accounts payable, accounts receivable, Excel, QuickBooks",
        "description": (
            "Own day-to-day bookkeeping for a mid-sized firm: maintain ledgers, "
            "reconcile bank statements, process AP/AR, and assist with month-end "
            "close."
        ),
    },
    {
        "title": "Financial Analyst",
        "company": "Beacon Capital",
        "location": "London",
        "salary": 70000,
        "required_skills": "Financial modelling, Excel, valuation, forecasting, SQL",
        "description": (
            "Build financial models, perform variance analysis, and produce "
            "monthly board reports. Strong Excel modelling skills required; "
            "SQL/Python is a plus."
        ),
    },

    # --- HR / People ---
    {
        "title": "HR Business Partner",
        "company": "Meridian Group",
        "location": "Remote",
        "salary": 65000,
        "required_skills": "Employee relations, performance management, coaching, HR policy",
        "description": (
            "Partner with department leaders on hiring, performance management, "
            "and employee relations. Coach managers on difficult conversations "
            "and policy interpretation."
        ),
    },
    {
        "title": "Technical Recruiter",
        "company": "Pivot Talent",
        "location": "Remote",
        "salary": 60000,
        "required_skills": "Sourcing, candidate screening, LinkedIn Recruiter, technical assessment, ATS tools",
        "description": (
            "Own full-cycle recruiting for engineering roles: source candidates, "
            "run screens, manage pipelines in the ATS, and partner with hiring "
            "managers on closing offers."
        ),
    },

    # --- Sales & Marketing ---
    {
        "title": "Account Executive",
        "company": "Lumio Sales",
        "location": "New York",
        "salary": 75000,
        "required_skills": "B2B sales, pipeline management, Salesforce, cold outreach, negotiation",
        "description": (
            "Sell SaaS to mid-market customers. Own the full pipeline from "
            "discovery through close. Hit a quarterly revenue target; OTE roughly "
            "double base."
        ),
    },
    {
        "title": "Digital Marketing Specialist",
        "company": "BrightPath Media",
        "location": "Remote",
        "salary": 55000,
        "required_skills": "Google Ads, Meta Ads, GA4, A/B testing, copywriting",
        "description": (
            "Plan and run paid acquisition campaigns across Google and Meta. "
            "Set up tracking, run A/B tests on creatives, and report on ROAS "
            "weekly."
        ),
    },
    {
        "title": "SEO Specialist",
        "company": "Arc Search",
        "location": "Remote",
        "salary": 50000,
        "required_skills": "On-page SEO, technical SEO, keyword research, Ahrefs, Google Search Console",
        "description": (
            "Improve organic rankings for B2B SaaS clients. Audit sites, fix "
            "technical issues, plan content briefs, and track keyword movement."
        ),
    },
    {
        "title": "Content Marketing Manager",
        "company": "Stonefield",
        "location": "Remote",
        "salary": 65000,
        "required_skills": "Editorial planning, long-form writing, SEO, content strategy, CMS",
        "description": (
            "Own the content calendar end-to-end. Commission articles, edit "
            "drafts, coordinate with SEO, and ensure every piece ladders up to "
            "demand-gen goals."
        ),
    },

    # --- Creative / Media ---
    {
        "title": "Graphic Designer",
        "company": "Glimmer Studio",
        "location": "Lisbon",
        "salary": 45000,
        "required_skills": "Adobe Illustrator, Photoshop, InDesign, brand identity, typography",
        "description": (
            "Design brand assets, print collateral, and marketing visuals for "
            "small-business clients. Strong typography and a clean portfolio "
            "expected."
        ),
    },
    {
        "title": "Video Editor",
        "company": "Reel Studio",
        "location": "Remote",
        "salary": 50000,
        "required_skills": "Adobe Premiere Pro, After Effects, color grading, motion graphics, sound design",
        "description": (
            "Edit short-form video content for social channels. Handle cuts, "
            "colour, light motion graphics, and sound balancing. Fast turnaround "
            "across multiple platforms."
        ),
    },
    {
        "title": "Copywriter",
        "company": "Inkwell Creative",
        "location": "Remote",
        "salary": 48000,
        "required_skills": "Copywriting, brand voice, editing, headlines, conversion-focused writing",
        "description": (
            "Write punchy copy across landing pages, ads, and email. Develop "
            "brand voice guidelines and ensure consistency across every "
            "customer touchpoint."
        ),
    },

    # --- Skilled trades ---
    {
        "title": "Licensed Electrician",
        "company": "Voltcraft Services",
        "location": "Glasgow",
        "salary": 42000,
        "required_skills": "Wiring, circuit installation, fault diagnosis, electrical safety codes",
        "description": (
            "Install and repair electrical systems in residential and light "
            "commercial properties. Must hold a valid electrician licence and "
            "follow current safety regulations."
        ),
    },
    {
        "title": "Plumber",
        "company": "Brookline Plumbing",
        "location": "Sheffield",
        "salary": 38000,
        "required_skills": "Pipe fitting, boiler servicing, leak detection, drainage systems",
        "description": (
            "Diagnose and repair domestic plumbing systems. Install bathrooms, "
            "service boilers, and respond to emergency callouts. Customer-facing "
            "role with a company van."
        ),
    },
    {
        "title": "Automotive Mechanic",
        "company": "Pinegrove Auto",
        "location": "Newcastle",
        "salary": 35000,
        "required_skills": "Engine diagnostics, brake systems, MOT inspections, hybrid vehicles",
        "description": (
            "Diagnose and repair cars from routine servicing to full engine "
            "rebuilds. Experience with hybrid powertrains is a strong plus."
        ),
    },

    # --- Hospitality ---
    {
        "title": "Head Chef",
        "company": "Olive & Lemon",
        "location": "Barcelona",
        "salary": 55000,
        "required_skills": "Menu design, kitchen management, food costing, Mediterranean cuisine",
        "description": (
            "Lead the kitchen of a busy 80-seat restaurant. Design seasonal "
            "menus, manage a team of seven, control food costs, and uphold "
            "quality on every plate."
        ),
    },
    {
        "title": "Barista",
        "company": "Daybreak Coffee",
        "location": "Edinburgh",
        "salary": 24000,
        "required_skills": "Espresso preparation, latte art, customer service, cash handling",
        "description": (
            "Pull excellent espresso shots, dial in grinders daily, and create "
            "a warm experience for regulars in a specialty coffee shop."
        ),
    },

    # --- Logistics / Operations ---
    {
        "title": "Warehouse Operations Manager",
        "company": "Cargo Quest",
        "location": "Rotterdam",
        "salary": 58000,
        "required_skills": "Inventory management, WMS, staff scheduling, KPIs, health & safety",
        "description": (
            "Run day-to-day warehouse operations: shift scheduling, inventory "
            "accuracy, dispatch SLAs, and safety compliance. Hands-on, on-site "
            "role."
        ),
    },
    {
        "title": "Long-Haul Truck Driver",
        "company": "Northwind Logistics",
        "location": "Chicago",
        "salary": 60000,
        "required_skills": "CDL Class A, logbook compliance, route planning, vehicle inspection",
        "description": (
            "Operate Class 8 tractor-trailers on multi-day interstate runs. "
            "Maintain compliant logs, perform pre-trip inspections, and "
            "communicate ETAs with dispatch."
        ),
    },

    # --- Customer support ---
    {
        "title": "Customer Support Representative",
        "company": "Helpwave",
        "location": "Remote",
        "salary": 38000,
        "required_skills": "Zendesk, written communication, troubleshooting, empathy, ticket triage",
        "description": (
            "Resolve customer queries over email and live chat. Triage tickets, "
            "escalate when needed, and feed recurring issues back to the product "
            "team."
        ),
    },

    # --- Non-software engineering / professional services ---
    {
        "title": "Civil Engineer",
        "company": "Keystone Infrastructure",
        "location": "Karachi",
        "salary": 52000,
        "required_skills": "AutoCAD, structural analysis, site supervision, project estimation",
        "description": (
            "Design and supervise construction of small commercial buildings. "
            "Produce drawings in AutoCAD, perform structural calculations, and "
            "visit sites to inspect progress."
        ),
    },
    {
        "title": "Legal Counsel (Commercial)",
        "company": "Ashford Legal",
        "location": "London",
        "salary": 95000,
        "required_skills": "Contract law, commercial agreements, negotiation, GDPR, due diligence",
        "description": (
            "Review and negotiate commercial contracts for a fast-growing "
            "tech company. Advise on data protection (GDPR), partnership "
            "agreements, and corporate matters."
        ),
    },
]


class Command(BaseCommand):
    help = "Wipe existing jobs and load ~45 diverse sample jobs (tech + non-tech) into Postgres + Qdrant."

    def handle(self, *args, **options):
        self.stdout.write("Ensuring Qdrant collections exist...")
        try:
            qdrant_service.ensure_collections()
        except qdrant_service.QdrantUnavailable as exc:
            self.stderr.write(self.style.ERROR(
                f"Qdrant is not reachable at startup: {exc}\n"
                "Start it with: docker run -d --name qdrant -p 6333:6333 qdrant/qdrant"
            ))
            return

        self.stdout.write("Wiping existing Job rows + Qdrant points...")
        with transaction.atomic():
            for job in Job.objects.all():
                job.delete()

        self.stdout.write(f"Inserting {len(SAMPLE_JOBS)} jobs...")
        for data in SAMPLE_JOBS:
            Job.objects.create(**data)

        self.stdout.write(self.style.SUCCESS(
            f"Done. {Job.objects.count()} jobs in Postgres, "
            f"and points upserted into the '{settings.QDRANT_JOBS_COLLECTION}' collection."
        ))
