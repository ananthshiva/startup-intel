// Skills the extension can recognise in a posting, by category. Categories
// match the site's job analysis, so the same advice templates apply.
// Each entry: [display name, ...extra spellings]. Matching is whole-word.

export const SKILLS = {
  technical: [
    ["Python"], ["Java"], ["JavaScript", "JS"], ["TypeScript", "TS"], ["Go", "Golang"], ["Rust"], ["C++", "CPP"], ["C#"],
    ["Kotlin"], ["Swift"], ["Scala"], ["Ruby"], ["PHP"], ["SQL"], ["NoSQL"], ["R"], ["Dart"],
    ["React", "ReactJS", "React.js"], ["React Native"], ["Next.js", "NextJS"], ["Angular"], ["Vue", "Vue.js"], ["Node.js", "NodeJS", "Node js"],
    ["Django"], ["Flask"], ["FastAPI"], ["Spring Boot", "Spring"], ["Ruby on Rails", "Rails"], ["Flutter"], ["Android"], ["iOS"],
    ["HTML"], ["CSS"], ["GraphQL"], ["REST APIs", "REST", "RESTful"], ["gRPC"], ["Microservices"], ["Distributed systems"],
    ["System design"], ["Data structures"], ["Algorithms"], ["Machine learning", "ML"], ["Deep learning"], ["NLP"],
    ["Computer vision"], ["LLMs", "LLM", "Large language models", "GenAI", "Generative AI"], ["PyTorch"], ["TensorFlow"],
    ["Statistics"], ["Data modelling", "Data modeling"], ["ETL"], ["Spark", "PySpark", "Apache Spark"], ["Kafka"], ["Airflow"],
    ["PostgreSQL", "Postgres"], ["MySQL"], ["MongoDB"], ["Redis"], ["Elasticsearch"], ["DynamoDB"], ["Cassandra"],
    ["AWS", "Amazon Web Services"], ["GCP", "Google Cloud"], ["Azure"], ["Docker"], ["Kubernetes", "K8s"], ["Terraform"],
    ["CI/CD"], ["Linux"], ["Networking"], ["Security", "Cybersecurity"], ["Testing", "Unit testing"], ["Automation testing", "Test automation"],
    ["Selenium"], ["Cypress"], ["Embedded systems", "Embedded"], ["Data engineering"], ["Data science"], ["DevOps"], ["SRE"],
  ],
  tool: [
    ["Excel", "MS Excel", "Microsoft Excel", "Advanced Excel"], ["Google Sheets"], ["Power BI", "PowerBI"], ["Tableau"], ["Looker"],
    ["Metabase"], ["Figma"], ["Sketch"], ["Adobe XD"], ["Photoshop"], ["Illustrator"], ["Jira"], ["Confluence"], ["Git", "GitHub", "GitLab"],
    ["Salesforce"], ["HubSpot"], ["Zoho"], ["SAP"], ["Tally"], ["Google Analytics", "GA4"], ["Mixpanel"], ["Amplitude"],
    ["Notion"], ["Postman"], ["Snowflake"], ["BigQuery"], ["dbt"], ["Jenkins"], ["Grafana"], ["Datadog"], ["Segment"], ["Webflow"],
    ["WordPress"], ["Canva"], ["Google Ads"], ["Meta Ads", "Facebook Ads"], ["SEMrush"], ["Ahrefs"], ["Zendesk"], ["Freshdesk"],
  ],
  analytical: [
    ["Data analysis", "Analytics", "Data analytics"], ["Problem solving", "Problem-solving"], ["A/B testing", "Experimentation"],
    ["Financial modelling", "Financial modeling"], ["Forecasting"], ["Market research"], ["Root cause analysis", "RCA"],
    ["Critical thinking"], ["Product sense"], ["User research"], ["Reporting"], ["Dashboards", "Dashboarding"], ["Metrics", "KPIs"],
  ],
  communication: [
    ["Communication", "Communication skills", "Verbal communication", "Written communication"], ["Stakeholder management"],
    ["Presentation", "Presentations", "Presentation skills"], ["Negotiation"], ["Writing", "Copywriting"], ["Storytelling"],
    ["Collaboration", "Cross-functional collaboration"], ["Customer handling", "Client handling", "Client management"],
  ],
  leadership: [
    ["Leadership"], ["Team management", "People management"], ["Mentoring", "Mentorship"], ["Ownership"],
    ["Project management", "Program management"], ["Hiring"], ["Strategy", "Strategic thinking"],
  ],
  domain: [
    ["Fintech"], ["Payments"], ["Lending"], ["Banking"], ["Insurance", "Insurtech"], ["E-commerce", "Ecommerce"], ["Quick commerce"],
    ["SaaS", "B2B SaaS"], ["Healthcare", "Healthtech"], ["Edtech"], ["Logistics", "Supply chain"], ["Retail"], ["Gaming"],
    ["Marketplaces", "Marketplace"], ["Ad tech", "Adtech"], ["Cybersecurity domain"], ["EV", "Electric vehicles"], ["D2C", "DTC"],
    ["Growth marketing", "Performance marketing"], ["SEO"], ["Content marketing"], ["Brand marketing", "Branding"], ["Sales", "B2B sales", "Inside sales"],
    ["Business development"], ["Account management"], ["Customer success"], ["Operations", "Ops"], ["Product management"],
    ["UI/UX", "UX", "UI design", "Product design"], ["Recruitment", "Talent acquisition"], ["Accounting"], ["Compliance"], ["GST"],
  ],
};
