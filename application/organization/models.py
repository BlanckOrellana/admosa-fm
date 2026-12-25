from django.db import models
from django.db.models.functions import Lower


class AreaQuerySet(models.QuerySet):
    def active(self):
        return self.filter(is_active=True)

    def inactive(self):
        return self.filter(is_active=False)


class Area(models.Model):
    name = models.CharField(max_length=120)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = AreaQuerySet.as_manager()

    class Meta:
        ordering = ["name", "id"]
        constraints = [
            models.UniqueConstraint(
                Lower("name"), name="organization_area_name_ci_unique"
            ),
        ]

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        self.name = self.name.strip()
        super().save(*args, **kwargs)


class ManagerArea(models.Model):
    manager = models.ForeignKey(
        "accounts.User",
        on_delete=models.CASCADE,
        related_name="managed_areas",
    )
    area = models.ForeignKey(
        Area,
        on_delete=models.PROTECT,
        related_name="manager_assignments",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["area__name", "manager__email"]
        constraints = [
            models.UniqueConstraint(
                fields=["manager", "area"],
                name="organization_manager_area_unique",
            )
        ]

    def __str__(self):
        return f"{self.manager.email} manages {self.area.name}"
