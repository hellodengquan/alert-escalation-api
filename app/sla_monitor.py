from datetime import datetime, timedelta
from typing import Optional, Dict, Any, List
from sqlalchemy import func, and_
from sqlalchemy.orm import Session
from fastapi import Depends

from .database import get_db
from . import models
from .timezone_utils import now_utc


class SLAMonitor:
    def __init__(self, db: Session):
        self.db = db

    def calculate_sla_metrics(
        self,
        tenant_id: Optional[int] = None,
        period_hours: int = 24
    ) -> Dict[str, Any]:
        end_time = now_utc()
        start_time = end_time - timedelta(hours=period_hours)

        query = self.db.query(models.AlertRecord).filter(
            models.AlertRecord.triggered_at >= start_time,
            models.AlertRecord.triggered_at <= end_time
        )

        if tenant_id is not None:
            query = query.filter(models.AlertRecord.tenant_id == tenant_id)

        alerts = query.all()
        total_alerts = len(alerts)

        alert_stats = {
            "total": total_alerts,
            "pending": sum(1 for a in alerts if a.status == models.AlertStatus.PENDING),
            "acknowledged": sum(1 for a in alerts if a.status == models.AlertStatus.ACKNOWLEDGED),
            "escalated": sum(1 for a in alerts if a.status == models.AlertStatus.ESCALATED),
            "resolved": sum(1 for a in alerts if a.status == models.AlertStatus.RESOLVED),
            "closed": sum(1 for a in alerts if a.status == models.AlertStatus.CLOSED),
            "auto_resolved": sum(1 for a in alerts if a.auto_resolved)
        }

        resolved_alerts = [a for a in alerts if a.status in [models.AlertStatus.RESOLVED, models.AlertStatus.CLOSED]]
        acknowledged_alerts = [a for a in alerts if a.acknowledged_at is not None]

        ack_times = []
        resolve_times = []

        for a in acknowledged_alerts:
            if a.acknowledged_at and a.triggered_at:
                ack_seconds = (a.acknowledged_at - a.triggered_at).total_seconds()
                if ack_seconds > 0:
                    ack_times.append(ack_seconds)

        for a in resolved_alerts:
            if a.resolved_at and a.triggered_at:
                resolve_seconds = (a.resolved_at - a.triggered_at).total_seconds()
                if resolve_seconds > 0:
                    resolve_times.append(resolve_seconds)

        def calculate_stats(values: List[float]) -> Dict[str, Optional[float]]:
            if not values:
                return {
                    "avg": None,
                    "median": None,
                    "p95": None
                }
            sorted_values = sorted(values)
            n = len(sorted_values)
            return {
                "avg": sum(values) / n,
                "median": sorted_values[n // 2] if n % 2 == 1 else (sorted_values[n // 2 - 1] + sorted_values[n // 2]) / 2,
                "p95": sorted_values[int(n * 0.95)] if n > 0 else None
            }

        ack_stats = calculate_stats(ack_times)
        resolve_stats = calculate_stats(resolve_times)

        response_time = {
            "avg_acknowledge_seconds": ack_stats["avg"],
            "avg_resolve_seconds": resolve_stats["avg"],
            "median_acknowledge_seconds": ack_stats["median"],
            "median_resolve_seconds": resolve_stats["median"],
            "p95_acknowledge_seconds": ack_stats["p95"],
            "p95_resolve_seconds": resolve_stats["p95"]
        }

        escalated_count = sum(1 for a in alerts if a.escalation_count > 0)
        escalation_counts = [a.escalation_count for a in alerts]

        escalation_stats = {
            "total_escalated": escalated_count,
            "escalation_rate": (escalated_count / total_alerts * 100) if total_alerts > 0 else 0,
            "avg_escalation_count": (sum(escalation_counts) / total_alerts) if total_alerts > 0 else 0,
            "max_escalation_count": max(escalation_counts) if escalation_counts else 0
        }

        sla_metrics = [
            {
                "name": "平均确认时间",
                "value": ack_stats["avg"] or 0,
                "unit": "秒",
                "target": 300,
                "achieved": ack_stats["avg"] is not None and ack_stats["avg"] <= 300
            },
            {
                "name": "平均解决时间",
                "value": resolve_stats["avg"] or 0,
                "unit": "秒",
                "target": 1800,
                "achieved": resolve_stats["avg"] is not None and resolve_stats["avg"] <= 1800
            },
            {
                "name": "告警升级率",
                "value": escalation_stats["escalation_rate"],
                "unit": "%",
                "target": 20,
                "achieved": escalation_stats["escalation_rate"] <= 20
            },
            {
                "name": "自动解决率",
                "value": (alert_stats["auto_resolved"] / total_alerts * 100) if total_alerts > 0 else 0,
                "unit": "%",
                "target": 30,
                "achieved": (alert_stats["auto_resolved"] / total_alerts * 100) >= 30 if total_alerts > 0 else True
            }
        ]

        severity_counts: Dict[str, int] = {}
        source_counts: Dict[str, int] = {}
        for a in alerts:
            severity_counts[a.severity] = severity_counts.get(a.severity, 0) + 1
            if a.source:
                source_counts[a.source] = source_counts.get(a.source, 0) + 1

        rule_escalation_counts = {}
        for a in alerts:
            if a.escalation_rule_id and a.escalation_count > 0:
                rule_id = a.escalation_rule_id
                if rule_id not in rule_escalation_counts:
                    rule_escalation_counts[rule_id] = {
                        "rule_id": rule_id,
                        "rule_name": a.escalation_rule.name if a.escalation_rule else f"Rule {rule_id}",
                        "escalation_count": 0
                    }
                rule_escalation_counts[rule_id]["escalation_count"] += 1

        top_escalated_rules = sorted(
            rule_escalation_counts.values(),
            key=lambda x: x["escalation_count"],
            reverse=True
        )[:10]

        return {
            "period_start": start_time,
            "period_end": end_time,
            "tenant_id": tenant_id,
            "alert_stats": alert_stats,
            "response_time": response_time,
            "escalation_stats": escalation_stats,
            "sla_metrics": sla_metrics,
            "alerts_by_severity": severity_counts,
            "alerts_by_source": source_counts,
            "top_escalated_rules": top_escalated_rules
        }


def get_sla_monitor(db: Session = Depends(get_db)):
    return SLAMonitor(db)
