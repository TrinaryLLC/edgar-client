from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class EdgarBaseModel(BaseModel):
    model_config = ConfigDict(extra="allow")


class FilingReference(EdgarBaseModel):
    name: str
    filingCount: int | None = None
    filingFrom: str | None = None
    filingTo: str | None = None


class RecentFiling(EdgarBaseModel):
    accessionNumber: str | None = None
    filingDate: str | None = None
    reportDate: str | None = None
    acceptanceDateTime: str | None = None
    act: str | None = None
    form: str | None = None
    fileNumber: str | None = None
    filmNumber: str | None = None
    items: str | None = None
    size: int | None = None
    isXBRL: int | bool | None = None
    isInlineXBRL: int | bool | None = None
    primaryDocument: str | None = None
    primaryDocDescription: str | None = None


class RecentFilings(EdgarBaseModel):
    accessionNumber: list[str] = Field(default_factory=list)
    filingDate: list[str | None] = Field(default_factory=list)
    reportDate: list[str | None] = Field(default_factory=list)
    acceptanceDateTime: list[str | None] = Field(default_factory=list)
    act: list[str | None] = Field(default_factory=list)
    form: list[str | None] = Field(default_factory=list)
    fileNumber: list[str | None] = Field(default_factory=list)
    filmNumber: list[str | None] = Field(default_factory=list)
    items: list[str | None] = Field(default_factory=list)
    size: list[int | None] = Field(default_factory=list)
    isXBRL: list[int | bool | None] = Field(default_factory=list)
    isInlineXBRL: list[int | bool | None] = Field(default_factory=list)
    primaryDocument: list[str | None] = Field(default_factory=list)
    primaryDocDescription: list[str | None] = Field(default_factory=list)

    def to_records(self) -> list[RecentFiling]:
        count = len(self.accessionNumber)
        records: list[RecentFiling] = []
        for index in range(count):
            records.append(
                RecentFiling(
                    accessionNumber=self.accessionNumber[index],
                    filingDate=_value_at(self.filingDate, index),
                    reportDate=_value_at(self.reportDate, index),
                    acceptanceDateTime=_value_at(self.acceptanceDateTime, index),
                    act=_value_at(self.act, index),
                    form=_value_at(self.form, index),
                    fileNumber=_value_at(self.fileNumber, index),
                    filmNumber=_value_at(self.filmNumber, index),
                    items=_value_at(self.items, index),
                    size=_value_at(self.size, index),
                    isXBRL=_value_at(self.isXBRL, index),
                    isInlineXBRL=_value_at(self.isInlineXBRL, index),
                    primaryDocument=_value_at(self.primaryDocument, index),
                    primaryDocDescription=_value_at(self.primaryDocDescription, index),
                )
            )
        return records


class SubmissionFilings(EdgarBaseModel):
    recent: RecentFilings = Field(default_factory=RecentFilings)
    files: list[FilingReference] = Field(default_factory=list)


class SubmissionResponse(EdgarBaseModel):
    cik: str
    entityType: str | None = None
    sic: str | None = None
    sicDescription: str | None = None
    ownerOrg: str | None = None
    insiderTransactionForOwnerExists: int | bool | None = None
    insiderTransactionForIssuerExists: int | bool | None = None
    name: str | None = None
    tickers: list[str] = Field(default_factory=list)
    exchanges: list[str] = Field(default_factory=list)
    ein: str | None = None
    description: str | None = None
    website: str | None = None
    investorWebsite: str | None = None
    category: str | None = None
    fiscalYearEnd: str | None = None
    stateOfIncorporation: str | None = None
    stateOfIncorporationDescription: str | None = None
    phone: str | None = None
    flags: str | None = None
    formerNames: list[dict[str, Any]] = Field(default_factory=list)
    filings: SubmissionFilings = Field(default_factory=SubmissionFilings)


class SubmissionHistoryPage(RecentFilings):
    pass


class XbrlFact(EdgarBaseModel):
    start: str | None = None
    end: str | None = None
    val: int | float | str | None = None
    accn: str | None = None
    fy: int | None = None
    fp: str | None = None
    form: str | None = None
    filed: str | None = None
    frame: str | None = None


class CompanyConceptData(EdgarBaseModel):
    label: str | None = None
    description: str | None = None
    units: dict[str, list[XbrlFact]] = Field(default_factory=dict)


class CompanyConceptResponse(CompanyConceptData):
    cik: int | str
    taxonomy: str
    tag: str
    entityName: str | None = None


class CompanyFactsResponse(EdgarBaseModel):
    cik: int | str
    entityName: str
    facts: dict[str, dict[str, CompanyConceptData]] = Field(default_factory=dict)


class FrameFact(EdgarBaseModel):
    cik: int | str | None = None
    entityName: str | None = None
    loc: str | None = None
    end: str | None = None
    val: int | float | str | None = None
    accn: str | None = None
    fy: int | None = None
    fp: str | None = None
    form: str | None = None
    filed: str | None = None
    frame: str | None = None


class FrameResponse(EdgarBaseModel):
    taxonomy: str
    tag: str
    ccp: str | None = None
    uom: str | None = None
    label: str | None = None
    description: str | None = None
    pts: int | None = None
    data: list[FrameFact] = Field(default_factory=list)


def _value_at(values: list[Any], index: int) -> Any:
    if index >= len(values):
        return None
    return values[index]
