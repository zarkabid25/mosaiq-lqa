from django.db import models


class STATUS_CHOICES(models.TextChoices):
    ACTIVE = "active", "Active"
    INACTIVE = "inactive", "Inactive"


class INDUSTRY_CHOICES(models.TextChoices):
    TECHNOLOGY = "technology", "Technology"
    HEALTHCARE = "healthcare", "Healthcare"
    FINANCE = "finance", "Finance"
    EDUCATION = "education", "Education"
    RETAIL = "retail", "Retail"
    MANUFACTURING = "manufacturing", "Manufacturing"
    LOGISTICS = "logistics", "Logistics"
    ENTERTAINMENT = "entertainment", "Entertainment"
    REAL_ESTATE = "real_estate", "Real Estate"
    AUTOMOTIVE = "automotive", "Automotive"
    TELECOMMUNICATIONS = "telecommunications", "Telecommunications"
    ENERGY = "energy", "Energy"
    GOVERNMENT = "government", "Government"
    NON_PROFIT = "non_profit", "Non-Profit"
    OTHER = "other", "Other"
