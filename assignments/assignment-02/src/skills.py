"""Canonical skill names, so "node", "NodeJS" and "Node.js" count as one skill."""
import re

# Keys are lowercase. Anything not listed keeps its original casing.
ALIASES = {
    "js": "JavaScript", "javascript": "JavaScript",
    "ts": "TypeScript", "typescript": "TypeScript",
    "node": "Node.js", "nodejs": "Node.js", "node.js": "Node.js",
    "react": "React", "react.js": "React", "reactjs": "React",
    "vue": "Vue.js", "vue.js": "Vue.js",
    "next": "Next.js", "next.js": "Next.js", "nextjs": "Next.js",
    "postgres": "PostgreSQL", "postgresql": "PostgreSQL",
    "mysql": "MySQL",
    "mongo": "MongoDB", "mongodb": "MongoDB",
    "k8s": "Kubernetes", "kubernetes": "Kubernetes",
    "aws": "AWS", "amazon web services": "AWS",
    "gcp": "Google Cloud", "google cloud": "Google Cloud", "google cloud platform": "Google Cloud",
    "azure": "Azure", "microsoft azure": "Azure",
    "c#": "C#", "csharp": "C#",
    ".net": ".NET", "dotnet": ".NET",
    "c++": "C++", "cpp": "C++",
    "html5": "HTML", "html": "HTML",
    "css3": "CSS", "css": "CSS",
    "sql": "SQL",
    "git": "Git",
    "github": "GitHub",
    "ci/cd": "CI/CD", "cicd": "CI/CD",
    "rest": "REST APIs", "restful": "REST APIs", "rest api": "REST APIs", "rest apis": "REST APIs",
    "rest/json": "REST APIs", "restful apis": "REST APIs",
    "ml": "Machine Learning", "machine learning": "Machine Learning",
    "ai": "AI", "artificial intelligence": "AI",
    "llm": "LLMs", "llms": "LLMs",
    "python": "Python",
    "java": "Java",
    "docker": "Docker",
    "linux": "Linux",
    "agile": "Agile", "scrum": "Agile",
}


def _clean(name):
    name = " ".join(str(name).split())
    # Strip only sentence punctuation; "+", "#" and a leading "." must survive for C++, C# and .NET.
    return re.sub(r"[\s,;:!?.]+$", "", name)


def skill_key(name):
    cleaned = _clean(name)
    key = cleaned.lower()
    return ALIASES.get(key, cleaned).lower()


def normalize_skill(name):
    cleaned = _clean(name)
    return ALIASES.get(cleaned.lower(), cleaned)


def dedupe_skills(names):
    seen, out = set(), []
    for name in names:
        canon = normalize_skill(name)
        if canon and skill_key(canon) not in seen:
            seen.add(skill_key(canon))
            out.append(canon)
    return out


if __name__ == "__main__":
    assert normalize_skill("  nodejs. ") == "Node.js"
    assert normalize_skill("Node") == "Node.js"
    assert normalize_skill("K8s") == "Kubernetes"
    assert normalize_skill("C++") == "C++"
    assert normalize_skill("cpp") == "C++"
    assert normalize_skill(".NET") == ".NET"
    assert normalize_skill("Amazon  Web Services") == "AWS"
    assert normalize_skill("Rust,") == "Rust"
    assert normalize_skill("FastAPI") == "FastAPI"
    assert skill_key("ReactJS") == skill_key("react") == "react"
    assert dedupe_skills(["JS", "React", "javascript", "reactjs", "Go"]) == ["JavaScript", "React", "Go"]
    print("skills OK")
