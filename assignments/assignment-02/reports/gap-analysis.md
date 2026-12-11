# Resume Gap Analysis

Generated 2026-12-10. Model: deepseek/deepseek-v4.1-flash-1017 (research) + google/gemini-3.6-flash (analysis). Cost: $0.0685. Web searches: 3.

## Summary

With a 3.9 GPA in Computer Programming and Analysis at Seneca Polytechnic and a full-stack project portfolio featuring React, TypeScript, Node.js, Express, and PostgreSQL, your core software stack strongly aligns with what Canadian employers demand for early 2027 co-op and intern positions. Your primary gap is AWS, which appears in 75% of analyzed job postings as a preferred skill but is currently missing from your resume. Additionally, while you have experience in automated testing, CI/CD, and machine learning, those skills are buried or omitted from your project descriptions. Reframing your existing hands-on experience as quick wins while pursuing AWS cloud deployment and LLM agent integration will place you in the top tier of candidates.

## How the resume matches the market

| Skill | % of postings | On the resume |
|---|---|---|
| Python | 75% | Listed |
| SQL | 75% | Listed |
| AWS | 75% | Missing |
| JavaScript | 50% | Listed |
| CI/CD | 50% | Missing |
| Git | 50% | Listed |
| Java | 37.5% | Listed |
| TypeScript | 37.5% | Listed |
| Node.js | 37.5% | Listed |
| React | 37.5% | Listed |
| LLMs | 37.5% | Missing |
| Algorithms | 25% | Missing |
| C# | 25% | Missing |
| Data structures | 25% | Missing |
| Go | 25% | Missing |
| HTML | 25% | Listed |
| MySQL | 25% | Listed |
| Object-oriented programming | 25% | Missing |
| unit testing | 25% | Missing |
| Agile | 25% | Listed |
| Azure | 25% | Missing |
| Jest | 25% | Missing |
| Playwright | 25% | Missing |
| REST APIs | 25% | Listed |
| Google Cloud | 25% | Missing |
| Machine Learning | 25% | Missing |
| NoSQL | 25% | Missing |
| Spark | 25% | Missing |

## Strengths

- **Core Full-Stack Stack (Python, SQL, JavaScript, React, Node.js)** (6 of 8 postings (75%) for Python and SQL; 4 of 8 (50%) for JavaScript; 3 of 8 (37.5%) for React and Node.js). Evidence: Skills section lists Python, SQL, JavaScript, TypeScript, React, Node.js, Express, and PostgreSQL; project experience includes 9-screen React/TypeScript Deepfake Detection frontend and a Node.js/Express Receipt Management API.. Highlight your ability to deliver end-to-end web applications by emphasizing PostgreSQL database integration alongside React/TypeScript UIs directly in your summary statement.
- **Professional Software Engineering & Cross-Functional Leadership** (6 of 8 postings (75%) ask for communication; 5 of 8 (62.5%) emphasize collaboration and teamwork). Evidence: 2.5 years as Senior Engineer at Charoen Pokphand Foods managing schedules, budgets, vendor reviews, and executive reporting; Seneca HELIX Entrepreneurship Intern validating StockMate.. Position your prior engineering role as proof of workplace maturity, project delivery, cross-functional communication, and technical leadership that sets you apart from standard 3rd-year CS students.
- **Version Control & Agile Methodology** (4 of 8 postings (50%) require Git; 2 of 8 (25%) request Agile and Jira). Evidence: Skills section explicitly lists Git, Jira, Agile, and SDLC; Receipt Management project evidence shows authoring 34 of 41 commits.. Emphasize your git workflow discipline and familiarity with sprint-based development across capstone and team projects.

## Gaps, triaged

### Quick wins (resume wording, today)

**CI/CD Pipeline Visibility** (keyword, high demand: 4 of 8 postings (50.0%))

- Now: Resume lists 'GitHub Actions' in the Skills section as a tool, but no project bullet shows an active pipeline.
- Why this level: The tool is already listed in your skills section; adding a specific bullet to your existing repository and resume requires under an hour.
- Action: Add a GitHub Actions YAML workflow to your Receipt Management repository that automatically installs dependencies and runs build checks on push. (GitHub Actions Documentation; 2 hours; free)
- Action: Update the Receipt Management project section on your resume to detail the automated CI pipeline using GitHub Actions. (15 minutes; free)

**Automated & Unit Testing (Jest, Playwright, Pytest)** (hard skill, medium demand: 2 of 8 postings (25.0%) request unit testing; 25.0% request Jest or Playwright)

- Now: Skills section lists 'Cypress' as a tool, but no project description mentions writing unit tests or automated test suites.
- Why this level: You already have Cypress in your skills section and solid JavaScript/TypeScript project experience; framing and writing initial test suites takes only a few days.
- Action: Add Jest and Supertest unit/integration tests covering authentication and API endpoints in your Receipt Management backend. (Jest Testing Framework; 1 weekend; free)
- Action: Implement a Playwright end-to-end automated UI test for the image upload and verdict workflows in your Deepfake Detection App. (Playwright Documentation; 1 weekend; free)

**Machine Learning Keyword Framing** (keyword, low demand: 2 of 8 postings (25.0%))

- Now: Technologies list 'YOLO' under Data Visualization Dashboard and keywords include 'AI-generated image detection', but the phrase 'Machine Learning' is not explicitly listed under skills.
- Why this level: You already have hands-on experience using computer vision (YOLO) and deepfake screening models, so this is purely a resume visibility fix.
- Action: Add 'Applied Machine Learning (YOLO, Computer Vision)' to your Skills section and highlight model evaluation metrics in your project descriptions. (30 minutes; free)

**Explicit Object-Oriented Programming (OOP) & NoSQL Keywords** (keyword, low demand: 2 of 8 postings (25.0%) for OOP; 2 of 8 (25.0%) for NoSQL)

- Now: Resume lists 'Java', 'C++', and 'MongoDB', but lacks the explicit ATS keywords 'Object-Oriented Programming' and 'NoSQL'.
- Why this level: The underlying technical competencies exist in your projects and coursework; only keyword adjustments on your resume are needed.
- Action: Update your Skills section to explicitly state 'Object-Oriented Programming (Java, C++, TypeScript)' and 'NoSQL Databases (MongoDB/Mongoose)'. (15 minutes; free)

### Short-term (days to weeks)

**Generative AI, LLM Frameworks & AI Agents** (hard skill, medium demand: 3 of 8 postings (37.5%))

- Now: Resume features a Deepfake Detection App using AI-generated image classification, but shows no direct work with LLMs, prompt engineering, or agentic tools.
- Why this level: Building a working LLM agent integration into an existing application using open-source frameworks requires 10 to 20 hours of hands-on learning.
- Action: Complete the free Hugging Face AI Agents Course covering smolagents and agent workflows. ([Hugging Face AI Agents Course](https://freecerthub.com/en/cert/huggingface-ai-agents); 2 weeks (10 hours/week); free)
- Action: Extend the Deepfake Detection App by integrating an LLM API to automatically generate natural-language forensic explanations alongside confidence scores. (OpenAI / Anthropic API Docs; 1 weekend; free)

**Data Structures & Algorithms Interview Readiness** (hard skill, low demand: 2 of 8 postings (25.0%))

- Now: No mention of Data Structures and Algorithms coursework or technical problem-solving on the resume.
- Why this level: Practicing core algorithm patterns and data structures for technical interview screens requires regular practice over several weeks.
- Action: Solve the NeetCode 150 practice problem set focusing on arrays, trees, graphs, and dynamic programming. (NeetCode 150; 4 weeks (5 hours/week); free)
- Action: Add 'Relevant Coursework: Data Structures & Algorithms, Database Systems' under your Seneca Polytechnic entry. (15 minutes; free)

### Medium-term (weeks to months)

**Amazon Web Services (AWS) Infrastructure** (hard skill, high demand: 6 of 8 postings (75.0%))

- Now: Skills section lists 'basic cloud concepts', but no AWS services are named or demonstrated in projects.
- Why this level: Developing practical proficiency with AWS services and earning a foundational credential requires 20 to 30 hours of focused study and project deployment work across several weeks.
- Action: Complete the free AWS Skill Builder Cloud Practitioner Essentials course and obtain the AWS Certified Cloud Practitioner credential. ([AWS Certified Cloud Practitioner (CLF-C02)](https://planetcert.com/resources/aws-cloud-practitioner-exam-fee-2026-current-price-and); 3 weeks (10 hours/week); USD $100 exam fee)
- Action: Deploy the Receipt Management Web App on AWS Free Tier using S3 for image storage, RDS for PostgreSQL, and EC2 or Lambda for API hosting. (AWS Free Tier Documentation; 1 weekend; free)

**Secondary Cloud Platforms (Azure & Google Cloud)** (hard skill, low demand: 2 of 8 postings (25.0%) for Azure; 2 of 8 (25.0%) for Google Cloud)

- Now: Neither Azure nor Google Cloud is listed on the resume.
- Why this level: Chasing secondary cloud platforms before mastering AWS is inefficient; if desired, basic certification takes several weeks of study.
- Action: After completing AWS certification, review Microsoft Learn's free preparation module for the Microsoft Certified: Azure Fundamentals (AZ-900) exam if targeting enterprise/finance roles. ([Microsoft Azure Fundamentals (AZ-900)](https://certiguard.io/certifications/azure-fundamentals-az-900); 2 weeks (10 hours/week); USD $99 exam fee)

**Enterprise & Systems Languages (C#, Go, PySpark)** (hard skill, low demand: 2 of 8 postings (25.0%) for C#; 2 of 8 (25.0%) for Go; 2 of 8 (25.0%) for Spark)

- Now: Resume focuses on Python, Java, C/C++, and JavaScript/TypeScript without exposure to C#, Go, or Spark.
- Why this level: Learning a new language backend ecosystem to production-ready depth takes weeks of dedicated project development; priority should remain on AWS and Python/Node full-stack strength.
- Action: If targeting specific enterprise backend job postings in financial services, build a small ASP.NET Core Web API microservice in C#. (Microsoft Learn C# Path; 3 weeks (10 hours/week); free)

## Unique value

- **2.5 Years Senior Engineering Leadership at Charoen Pokphand Foods**: Most co-op candidates have zero professional workplace experience. Your track record of managing project budgets, vendor evaluations, cross-functional engineering teams, and executive briefings demonstrates immediate workplace maturity. How to present it: Highlight your professional background in your resume summary and interview answers, framing yourself as a mature career switcher who understands project ownership and business outcomes.
- **Interdisciplinary STEM Degree (Nanotechnology Engineering, B.Eng.)**: Demonstrates rigorous mathematical, analytical, and scientific problem-solving ability alongside your high 3.9 GPA in Computer Programming. How to present it: Keep your B.Eng. degree visible in your education section to signal strong academic foundations and engineering analytical discipline.
- **Entrepreneurship & Rapid Product Validation (Seneca HELIX Internship)**: Proves product thinking, user research capability, and independent initiative by taking the StockMate prototype from validation to roadmap. How to present it: Frame your Seneca HELIX experience to highlight self-driven initiative, product validation skills, and full-lifecycle system planning.

## Priority plan (next three months)

1. Step 1 (Quick Win): Update resume keywords to explicitly list 'Object-Oriented Programming (Java, C++)', 'NoSQL (MongoDB)', 'Applied Machine Learning (YOLO)', and add 'Relevant Coursework: Data Structures & Algorithms'.
2. Step 2 (Quick Win): Configure a GitHub Actions CI pipeline in your Receipt Management repository and add automated testing details (Jest/Cypress) to your project bullet points.
3. Step 3 (Short Term): Integrate automated unit/integration tests with Jest and Playwright across your backend API and React capstone frontend.
4. Step 4 (Short Term & AI Trend): Complete the Hugging Face AI Agents course and add LLM-based explanation generation to your Deepfake Detection App.
5. Step 5 (Medium Term & High Market Demand): Study for and earn the AWS Certified Cloud Practitioner (CLF-C02) credential.
6. Step 6 (Medium Term): Deploy your full-stack Receipt Management application onto AWS infrastructure (S3, RDS, EC2/Lambda) to prove hands-on cloud deployment capability.

## Searches run

- AWS Certified Cloud Practitioner CLF-C02 exam fee cost USD 2026
- Hugging Face Agents Course free LLM course duration units
- Microsoft AZ-900 Azure Fundamentals exam price USD
