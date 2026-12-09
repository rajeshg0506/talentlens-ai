"""Generate realistic sample PDF and DOCX resumes for testing."""
import os
import docx
import pymupdf

SAMPLE_RESUMES = [
    {
        "filename": "aarav_sharma_ml_engineer.pdf",
        "type": "pdf",
        "lines": [
            "Aarav Sharma",
            "aarav.sharma@example.com | +91 98201-44556 | Bengaluru",
            "Summary",
            "Machine Learning and Python Backend Engineer with 4 years of experience building NLP and Flask applications.",
            "Technical Skills",
            "Python, Flask, MySQL, SQL, Scikit-learn, NLP, Pandas, NumPy, TensorFlow, Git, Docker, AWS",
            "Work Experience",
            "Senior ML Engineer at InnovateAI Technologies (Jan 2022 - Present)",
            "- Built TF-IDF and cosine similarity document screening APIs using Python, Flask, and Scikit-learn.",
            "- Managed MySQL schemas and automated Docker deployments on AWS.",
            "Software Developer at DataPulse Systems (Jun 2020 - Dec 2021)",
            "- Developed Pandas and NumPy ETL pipelines for customer text analytics.",
            "Education",
            "B.Tech in Computer Science and Engineering, IIIT Bangalore (2020)",
            "Certifications",
            "- AWS Certified Developer Associate",
            "- DeepLearning.AI NLP Specialization",
            "Projects",
            "- Automated Resume Screening Engine using Scikit-learn and MySQL",
        ],
    },
    {
        "filename": "priya_nair_backend_dev.docx",
        "type": "docx",
        "lines": [
            "Priya Nair",
            "priya.nair@example.com | +91 97450-11223",
            "Summary",
            "Backend Python Developer with 2.5 years of experience in Flask, Django, and relational databases.",
            "Technical Skills",
            "Python, Flask, Django, SQL, MySQL, PostgreSQL, HTML, CSS, JavaScript, Git, REST API",
            "Work Experience",
            "Python Developer at FinStack Solutions (2022 - 2024)",
            "- Designed REST APIs in Flask integrated with MySQL and automated pytest suites.",
            "Education",
            "Bachelor of Engineering in Information Technology (2021)",
            "Projects",
            "- Inventory & Order Analytics Dashboard with Chart.js and Flask",
        ],
    },
    {
        "filename": "rohan_verma_junior_analyst.pdf",
        "type": "pdf",
        "lines": [
            "Rohan Verma",
            "rohan.verma@example.com",
            "Summary",
            "Entry-level Data Analyst eager to apply Python and SQL skills to business analytics.",
            "Technical Skills",
            "Python, SQL, Pandas, Excel, Data Visualization, Git",
            "Work Experience",
            "Data Analyst Intern at RetailMetrics Labs (Jan 2024 - Jun 2024)",
            "- Cleaned sales datasets in Pandas and created summary dashboards.",
            "Education",
            "B.Sc in Statistics (2023)",
            "Certifications",
            "- Google Data Analytics Certificate",
        ],
    },
]


def generate_all(output_dir: str = None):
    if output_dir is None:
        output_dir = os.path.dirname(os.path.abspath(__file__))
    os.makedirs(output_dir, exist_ok=True)

    for item in SAMPLE_RESUMES:
        out_path = os.path.join(output_dir, item["filename"])
        if item["type"] == "pdf":
            doc = pymupdf.open()
            page = doc.new_page()
            y = 56
            for line in item["lines"]:
                page.insert_text((48, y), line, fontsize=10.5)
                y += 18
            doc.save(out_path)
            doc.close()
        elif item["type"] == "docx":
            document = docx.Document()
            for line in item["lines"]:
                document.add_paragraph(line)
            document.save(out_path)
        print(f"Generated: {out_path}")


if __name__ == "__main__":
    generate_all()
