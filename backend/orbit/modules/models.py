"""Imports every model so that metadata is complete for migrations and relationships."""

from orbit.core.db import Base
from orbit.modules.accounts.models import LoginSession, User
from orbit.modules.areas.models import Area
from orbit.modules.assistant.models import Action, Conversation, Message
from orbit.modules.calendar.models import CalendarSource, Event, EventException
from orbit.modules.files.models import File
from orbit.modules.imports.models import Import
from orbit.modules.notifications.models import Notification, PushSubscription, Reminder
from orbit.modules.pages.models import Page, PageVersion
from orbit.modules.planner.models import PlanBlock, Proposal, TimeEntry
from orbit.modules.rhythm.models import Goal, Habit, HabitLog
from orbit.modules.study.models import Course, GradeComponent, Material, Term
from orbit.modules.wishlist.models import WishItem
from orbit.modules.work.models import Milestone, Project, Task, TaskDependency

__all__ = [
    "Action", "Area", "Base", "CalendarSource", "Conversation", "Course", "Event", "EventException", "File", "Goal",
    "GradeComponent", "Habit", "HabitLog", "Import", "LoginSession", "Material", "Message", "Milestone",
    "Notification", "Page", "PageVersion", "PlanBlock", "Project", "Proposal", "PushSubscription",
    "Reminder", "Task", "TaskDependency", "Term", "TimeEntry", "User", "WishItem",
]  # fmt: skip
