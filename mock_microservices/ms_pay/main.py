"""
mock_microservices/ms_pay/main.py
=================================
Microservice SOAP de démonstration : Passerelle de paiement bancaire.
Port par défaut : 8083
Expose :
  - GET  /health -> Statut JSON
  - GET  /wsdl   -> Contrat WSDL 1.1 XML
  - POST /soap   -> Enveloppe SOAP 1.1 (Opération : processPayment)
"""

import uuid
from typing import Any

import uvicorn
from fastapi import FastAPI, HTTPException, Request, Response, status
from lxml import etree

app = FastAPI(
    title="Mock Microservice Pay (SOAP)",
    description="Service SOAP 1.1 pour le traitement des paiements bancaires",
    version="1.0.0",
)

WSDL_CONTENT = """<?xml version="1.0" encoding="UTF-8"?>
<wsdl:definitions name="PayService"
    targetNamespace="http://orchestrateur.local/pay"
    xmlns:tns="http://orchestrateur.local/pay"
    xmlns:soap="http://schemas.xmlsoap.org/wsdl/soap/"
    xmlns:xsd="http://www.w3.org/2001/XMLSchema"
    xmlns:wsdl="http://schemas.xmlsoap.org/wsdl/">

    <wsdl:types>
        <xsd:schema targetNamespace="http://orchestrateur.local/pay" elementFormDefault="qualified">
            <xsd:element name="processPaymentRequest">
                <xsd:complexType>
                    <xsd:sequence>
                        <xsd:element name="userId" type="xsd:int" minOccurs="0"/>
                        <xsd:element name="amount" type="xsd:decimal"/>
                        <xsd:element name="currency" type="xsd:string" default="EUR"/>
                    </xsd:sequence>
                </xsd:complexType>
            </xsd:element>
            <xsd:element name="processPaymentResponse">
                <xsd:complexType>
                    <xsd:sequence>
                        <xsd:element name="transactionId" type="xsd:string"/>
                        <xsd:element name="status" type="xsd:string"/>
                        <xsd:element name="amountProcessed" type="xsd:decimal"/>
                        <xsd:element name="message" type="xsd:string"/>
                    </xsd:sequence>
                </xsd:complexType>
            </xsd:element>
        </xsd:schema>
    </wsdl:types>

    <wsdl:message name="processPaymentRequestMessage">
        <wsdl:part name="parameters" element="tns:processPaymentRequest"/>
    </wsdl:message>
    <wsdl:message name="processPaymentResponseMessage">
        <wsdl:part name="parameters" element="tns:processPaymentResponse"/>
    </wsdl:message>

    <wsdl:portType name="PayPortType">
        <wsdl:operation name="processPayment">
            <wsdl:input message="tns:processPaymentRequestMessage"/>
            <wsdl:output message="tns:processPaymentResponseMessage"/>
        </wsdl:operation>
    </wsdl:portType>

    <wsdl:binding name="PaySoapBinding" type="tns:PayPortType">
        <soap:binding style="document" transport="http://schemas.xmlsoap.org/soap/http"/>
        <wsdl:operation name="processPayment">
            <soap:operation soapAction="http://orchestrateur.local/pay/processPayment"/>
            <wsdl:input><soap:body use="literal"/></wsdl:input>
            <wsdl:output><soap:body use="literal"/></wsdl:output>
        </wsdl:operation>
    </wsdl:binding>

    <wsdl:service name="PayService">
        <wsdl:port name="PayPort" binding="tns:PaySoapBinding">
            <soap:address location="http://127.0.0.1:8083/soap"/>
        </wsdl:port>
    </wsdl:service>
</wsdl:definitions>
"""


@app.get("/health", summary="Contrôle de santé")
def health_check() -> dict[str, str]:
    return {"status": "UP", "service": "ms_pay", "protocol": "SOAP"}


@app.get("/wsdl", summary="Obtenir le contrat WSDL 1.1")
def get_wsdl() -> Response:
    return Response(content=WSDL_CONTENT, media_type="text/xml; charset=utf-8")


@app.post("/soap", summary="Point de terminaison de l'enveloppe SOAP 1.1")
async def soap_endpoint(request: Request) -> Response:
    """Traite les requêtes SOAP 1.1 et retourne une enveloppe SOAP valide."""
    raw_body = await request.body()
    if not raw_body:
        return _build_soap_fault("Client", "Corps de requête XML SOAP vide.", status.HTTP_400_BAD_REQUEST)

    try:
        parser = etree.XMLParser(recover=True, remove_blank_text=True)
        root = etree.fromstring(raw_body, parser=parser)
    except Exception as exc:
        return _build_soap_fault("Client", f"Erreur de syntaxe XML : {exc}", status.HTTP_400_BAD_REQUEST)

    # Extraction des paramètres dans le Body
    body_elem = root.find(".//{http://schemas.xmlsoap.org/soap/envelope/}Body")
    if body_elem is None or len(body_elem) == 0:
        return _build_soap_fault("Client", "Élément <soapenv:Body> manquant ou vide.", status.HTTP_400_BAD_REQUEST)

    op_elem = body_elem[0]
    tag_name = op_elem.tag.split("}")[-1]

    # Extraction du montant
    amount_str = "100.00"
    for elem in op_elem.iter():
        if elem.tag.endswith("amount") and elem.text:
            amount_str = elem.text.strip()
            break

    try:
        amount_val = float(amount_str)
        if amount_val <= 0:
            return _build_soap_fault("Client", "Le montant à débiter doit être supérieur à zéro.", status.HTTP_400_BAD_REQUEST)
    except ValueError:
        amount_val = 100.00

    txn_id = f"TXN-{uuid.uuid4().hex[:10].upper()}"

    # Construction de la réponse SOAP 1.1
    soap_response_xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<soapenv:Envelope xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/" xmlns:tns="http://orchestrateur.local/pay">
    <soapenv:Header/>
    <soapenv:Body>
        <tns:processPaymentResponse>
            <tns:transactionId>{txn_id}</tns:transactionId>
            <tns:status>APPROVED</tns:status>
            <tns:amountProcessed>{amount_val:.2f}</tns:amountProcessed>
            <tns:message>Paiement bancaire autorise et debite avec succes.</tns:message>
        </tns:processPaymentResponse>
    </soapenv:Body>
</soapenv:Envelope>
"""

    return Response(
        content=soap_response_xml,
        media_type="text/xml; charset=utf-8",
        status_code=status.HTTP_200_OK,
    )


def _build_soap_fault(fault_code: str, fault_string: str, http_code: int) -> Response:
    fault_xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<soapenv:Envelope xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/">
    <soapenv:Body>
        <soapenv:Fault>
            <faultcode>soapenv:{fault_code}</faultcode>
            <faultstring>{fault_string}</faultstring>
        </soapenv:Fault>
    </soapenv:Body>
</soapenv:Envelope>
"""
    return Response(
        content=fault_xml,
        media_type="text/xml; charset=utf-8",
        status_code=http_code,
    )


if __name__ == "__main__":
    uvicorn.run("mock_microservices.ms_pay.main:app", host="0.0.0.0", port=8083, reload=False)