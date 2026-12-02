select 'z_old.xml'::text as file_name,
    '<observations timestamp="1704067200"><station><name>Tallinn-Harku</name><wmocode>26038</wmocode></station><station><name>Türi</name><wmocode>26135</wmocode></station></observations>'::xml as raw_payload
union all
select 'a_new.xml',
    '<observations timestamp="1704153600"><station><name>Tallinn-Harku</name><wmocode>25000</wmocode></station><station><name>Türi</name><wmocode></wmocode></station></observations>'::xml
union all
select 'b_tie.xml',
    '<observations timestamp="1704153600"><station><name>Tallinn-Harku</name><wmocode>24000</wmocode></station></observations>'::xml
