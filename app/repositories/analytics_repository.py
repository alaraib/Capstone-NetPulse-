from datetime import UTC

from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.orm import Session

from app.db.models import AlertRow, DeviceRow
from app.models import (
    AnalyticsAlertResponse,
    DeviceAlertAnalytics,
    DeviceAnalyticsResponse,
    DeviceTypeAnalytics,
)


class SQLAlchemyAnalyticsRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get_device_analytics(self) -> DeviceAnalyticsResponse:
        supported_type = or_(
            DeviceRow.device_type == "router",
            DeviceRow.device_type == "switch",
            DeviceRow.device_type == "server",
        )
        totals = self.session.execute(
            select(
                func.count(DeviceRow.device_id),
                func.count(
                    case(
                        (
                            and_(DeviceRow.status == "online", supported_type),
                            DeviceRow.device_id,
                        )
                    )
                ),
                func.count(
                    case(
                        (
                            and_(DeviceRow.status == "offline", supported_type),
                            DeviceRow.device_id,
                        )
                    )
                ),
            )
        ).one()

        type_rows = self.session.execute(
            select(
                DeviceRow.device_type,
                func.count(DeviceRow.device_id),
                func.count(
                    case(
                        (
                            and_(DeviceRow.status == "online", supported_type),
                            DeviceRow.device_id,
                        )
                    )
                ),
                func.count(
                    case(
                        (
                            and_(DeviceRow.status == "offline", supported_type),
                            DeviceRow.device_id,
                        )
                    )
                ),
            )
            .group_by(DeviceRow.device_type)
            .order_by(DeviceRow.device_type)
        ).all()
        devices_by_type = [
            DeviceTypeAnalytics(
                device_type=device_type,
                total_count=total_count,
                online_count=online_count,
                offline_count=offline_count,
            )
            for device_type, total_count, online_count, offline_count in type_rows
        ]

        alert_counts = self.session.execute(
            select(
                DeviceRow.device_id,
                DeviceRow.name,
                DeviceRow.device_type,
                func.count(AlertRow.id).label("alert_count"),
                func.max(AlertRow.timestamp).label("latest_timestamp"),
            )
            .outerjoin(AlertRow, AlertRow.device_id == DeviceRow.device_id)
            .group_by(
                DeviceRow.device_id,
                DeviceRow.name,
                DeviceRow.device_type,
            )
            .order_by(DeviceRow.device_id)
        ).all()

        latest_by_device = (
            select(
                AlertRow.id.label("alert_id"),
                func.row_number()
                .over(
                    partition_by=AlertRow.device_id,
                    order_by=(AlertRow.timestamp.desc(), AlertRow.id.desc()),
                )
                .label("alert_rank"),
            )
            .subquery()
        )
        latest_rows = self.session.execute(
            select(
                AlertRow.id,
                AlertRow.device_id,
                DeviceRow.name,
                DeviceRow.device_type,
                AlertRow.message,
                AlertRow.timestamp,
            )
            .join(latest_by_device, latest_by_device.c.alert_id == AlertRow.id)
            .outerjoin(DeviceRow, DeviceRow.device_id == AlertRow.device_id)
            .where(latest_by_device.c.alert_rank == 1)
            .order_by(AlertRow.timestamp.desc(), AlertRow.id.desc())
        ).all()
        latest_per_device = [self._alert(row) for row in latest_rows]
        latest_alerts = latest_per_device[:10]
        latest_by_id = {alert.device_id: alert for alert in latest_per_device}
        alert_counts_by_device = [
            DeviceAlertAnalytics(
                device_id=device_id,
                device_name=name,
                device_type=device_type,
                alert_count=alert_count,
                latest_alert=latest_by_id.get(device_id),
            )
            for device_id, name, device_type, alert_count, _ in alert_counts
        ]

        repeated_rows = self.session.execute(
            select(
                DeviceRow.device_id,
                DeviceRow.name,
                DeviceRow.device_type,
                func.count(AlertRow.id).label("alert_count"),
            )
            .join(AlertRow, AlertRow.device_id == DeviceRow.device_id)
            .group_by(
                DeviceRow.device_id,
                DeviceRow.name,
                DeviceRow.device_type,
            )
            .having(func.count(AlertRow.id) > 1)
            .order_by(func.count(AlertRow.id).desc(), DeviceRow.device_id)
        ).all()
        repeated_alert_devices = [
            DeviceAlertAnalytics(
                device_id=device_id,
                device_name=name,
                device_type=device_type,
                alert_count=alert_count,
                latest_alert=latest_by_id.get(device_id),
            )
            for device_id, name, device_type, alert_count in repeated_rows
        ]

        total_alerts = self.session.scalar(select(func.count(AlertRow.id))) or 0
        return DeviceAnalyticsResponse(
            total_devices=totals[0],
            online_devices=totals[1],
            offline_devices=totals[2],
            total_alerts=total_alerts or 0,
            repeated_alert_device_count=len(repeated_alert_devices),
            devices_by_type=devices_by_type,
            alert_counts_by_device=alert_counts_by_device,
            repeated_alert_devices=repeated_alert_devices,
            latest_alerts=latest_alerts,
        )

    @staticmethod
    def _alert(row) -> AnalyticsAlertResponse:
        return AnalyticsAlertResponse(
            alert_id=row.id,
            device_id=row.device_id,
            device_name=row.name,
            device_type=row.device_type,
            message=row.message,
            timestamp=(
                row.timestamp.replace(tzinfo=UTC)
                if row.timestamp.tzinfo is None
                else row.timestamp
            ),
        )